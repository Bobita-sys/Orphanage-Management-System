
from flask import Flask, request, jsonify, session
import mysql.connector
import re
import os
import secrets
from datetime import date
from decimal import Decimal, InvalidOperation
from threading import RLock
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY') or secrets.token_hex(32)
db_lock = RLock()


@app.before_request
def lock_database_cursor():
    db_lock.acquire()


@app.after_request
def add_cors_headers(response):
    try:
        origin = request.headers.get('Origin', '')
        if re.fullmatch(r'https?://(?:localhost|127\.0\.0\.1)(?::\d+)?', origin):
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
            response.headers['Vary'] = 'Origin'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    finally:
        db_lock.release()
    return response

# --- Database connection ---
db = mysql.connector.connect(
    host=os.environ.get('DB_HOST', 'localhost'),
    user=os.environ.get('DB_USER', 'root'),
    password=os.environ.get('DB_PASSWORD', ''),
    database=os.environ.get('DB_NAME', 'orphanagedb')
)
cursor = db.cursor(dictionary=True)


PRIVATE_FIELDS = {
    'children': {'Email'},
    'donors': {'email'},
    'staff': {'office_phone'},
    'adoption': {'adopter_name', 'adopter_contact', 'adoption_date'},
}

def begin_write_transaction():
    if db.in_transaction:
        db.rollback()
    db.start_transaction(isolation_level='READ COMMITTED')


def rollback_write_transaction():
    if db.in_transaction:
        db.rollback()


def validate_record_data(table_name, data, fields):
    text_limits = {
        'children': {'name': 15, 'gender': 6, 'Email': 30},
        'adoption': {'adopter_name': 20, 'adopter_contact': 15},
        'donors': {'name': 20, 'email': 20},
        'staff': {'name': 30, 'role': 30, 'office_phone': 15},
        'health_records': {'health_status': 30},
    }
    integer_fields = {
        'children': {'child_id', 'age'},
        'adoption': {'child_id'},
        'donations': {'donor_id'},
        'health_records': {'child_id'},
    }
    date_fields = {
        'children': {'Admission_date'},
        'adoption': {'adoption_date'},
        'donations': {'donation_date'},
        'health_records': {'checkup_date'},
    }

    for field in fields:
        value = data[field]
        if value is None or value == '':
            continue
        if field in text_limits.get(table_name, {}):
            if not isinstance(value, str):
                return f'{field} must be text.'
            if len(value.strip()) > text_limits[table_name][field]:
                return f'{field} must be {text_limits[table_name][field]} characters or fewer.'
        if field in integer_fields.get(table_name, set()):
            if not isinstance(value, int) or isinstance(value, bool):
                return f'{field} must be a whole number.'
            if value < 0 or (field in ('child_id', 'donor_id') and value == 0):
                return f'{field} must be a positive number.'
        if field in date_fields.get(table_name, set()):
            if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                return f'{field} must be a date in YYYY-MM-DD format.'
            try:
                date.fromisoformat(value)
            except ValueError:
                return f'{field} must be a valid date in YYYY-MM-DD format.'

    if table_name == 'children':
        if data.get('Status') not in (None, '', 'Active', 'Adopted'):
            return 'Status must be Active or Adopted.'
        if data.get('Email') and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', data['Email']):
            return 'Enter a valid email address.'
    elif table_name == 'adoption':
        if data.get('status') not in (None, '', 'pending', 'approved', 'rejected'):
            return 'Status must be pending, approved, or rejected.'
    elif table_name == 'donations':
        if data.get('donation_type') not in (None, '', 'cash', 'goods', 'services'):
            return 'Donation type must be cash, goods, or services.'
        amount = data.get('donation_amount')
        if amount not in (None, ''):
            try:
                if not Decimal(str(amount)).is_finite() or Decimal(str(amount)) < 0:
                    return 'Donation amount must be a finite nonnegative number.'
            except InvalidOperation:
                return 'Donation amount must be a valid number.'
    elif table_name == 'donors':
        email = data.get('email')
        if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
            return 'Enter a valid email address.'
    return None


def current_user_role():
    user_id = session.get('user_id')
    if not user_id:
        return None
    cursor.execute("SELECT role FROM users WHERE user_id = %s", (user_id,))
    user = cursor.fetchone()
    if not user:
        session.clear()
        return None
    return user['role']


def redact_private_fields(table_name, rows, role):
    if role == 'admin':
        return rows
    private_fields = PRIVATE_FIELDS.get(table_name, set())
    return [
        {key: value for key, value in row.items() if key not in private_fields}
        for row in rows
    ]


# --- Test routes ---
@app.route('/')
def home():
    return "Flask is working!"

@app.route('/hello')
def hello():
    return "Backend is connected!"

# --- Real database routes ---
@app.route('/children')
def get_children():
    if not session.get('user_id'):
        return jsonify({'message': 'Sign in to view database records.'}), 401
    role = current_user_role()
    if role is None:
        return jsonify({'message': 'Your account is no longer available. Sign in again.'}), 401
    cursor.execute("SELECT * FROM children")
    return jsonify(redact_private_fields('children', cursor.fetchall(), role))


@app.route('/summary')
def summary():
    if not session.get('user_id'):
        return jsonify({'message': 'Sign in to view database records.'}), 401
    tables = ['children', 'donations', 'donors', 'health_records', 'staff', 'adoption']
    counts = {}

    for table in tables:
        cursor.execute(f"SELECT COUNT(*) AS total FROM {table}")
        counts[table] = cursor.fetchone()['total']

    return jsonify(counts)


@app.route('/records/<table_name>')
def records(table_name):
    if not session.get('user_id'):
        return jsonify({'message': 'Sign in to view database records.'}), 401
    allowed_tables = {
        'children', 'donations', 'donors', 'health_records', 'staff', 'adoption'
    }

    if table_name not in allowed_tables:
        return jsonify({'message': 'Unknown table.'}), 404

    role = current_user_role()
    if role is None:
        return jsonify({'message': 'Your account is no longer available. Sign in again.'}), 401
    if table_name == 'adoption':
        if role == 'admin':
            cursor.execute(
                "SELECT adoption_id, child_id, adopter_name, adopter_contact, "
                "adoption_date, status, submitted_at FROM adoption"
            )
        else:
            cursor.execute("SELECT adoption_id, child_id, status, submitted_at FROM adoption")
    else:
        cursor.execute(f"SELECT * FROM {table_name}")
    return jsonify(redact_private_fields(table_name, cursor.fetchall(), role))


API_TABLES = {
    'children': {
        'primary_key': 'child_id',
        'columns': ('child_id', 'name', 'age', 'gender', 'Admission_date', 'Status', 'Email'),
        'required': ('child_id', 'Admission_date'),
    },
    'adoption': {
        'primary_key': 'adoption_id',
        'columns': ('child_id', 'adopter_name', 'adopter_contact', 'adoption_date', 'status'),
        'required': ('adopter_name',),
    },
    'donations': {
        'primary_key': 'donation_id',
        'columns': ('donor_id', 'donation_type', 'donation_amount', 'donation_date'),
        'required': ('donation_type', 'donation_date'),
    },
    'donors': {
        'primary_key': 'donor_id',
        'columns': ('name', 'email'),
        'required': ('name',),
    },
    'health_records': {
        'primary_key': 'record_id',
        'columns': ('child_id', 'checkup_date', 'health_status'),
        'required': ('checkup_date',),
    },
    'staff': {
        'primary_key': 'staff_id',
        'columns': ('name', 'role', 'office_phone'),
        'required': ('name', 'role'),
    },
}

VERSIONED_TABLES = set(API_TABLES)


def api_table_config(table_name):
    return API_TABLES.get(table_name)


def require_admin():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'message': 'Sign in before changing database records.'}), 401

    cursor.execute("SELECT role FROM users WHERE user_id = %s", (user_id,))
    user = cursor.fetchone()
    if not user:
        session.clear()
        return jsonify({'message': 'Your account is no longer available. Sign in again.'}), 401
    if user['role'] != 'admin':
        return jsonify({'message': 'Administrator access is required to change records.'}), 403
    return None


@app.route('/api/reports')
def api_reports():
    permission_error = require_admin()
    if permission_error:
        return permission_error

    try:
        cursor.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM children WHERE Status = 'Active') AS active_children,
                (SELECT COUNT(*) FROM adoption WHERE status = 'pending') AS pending_adoptions,
                (SELECT COUNT(*) FROM donations WHERE donation_type = 'cash') AS cash_donation_count,
                (SELECT COALESCE(SUM(donation_amount), 0)
                    FROM donations WHERE donation_type = 'cash') AS cash_donation_total,
                (SELECT COALESCE(AVG(donation_amount), 0)
                    FROM donations WHERE donation_type = 'cash') AS average_cash_donation,
                (SELECT COUNT(*)
                    FROM children AS c
                    WHERE c.Status = 'Active'
                      AND NOT EXISTS (
                          SELECT 1
                          FROM adoption AS a
                          WHERE a.child_id = c.child_id AND a.status = 'approved'
                      )
                ) AS active_children_without_approved_adoption
            """
        )
        summary_row = cursor.fetchone()
        summary_data = {
            key: float(value) if key in ('cash_donation_total', 'average_cash_donation') else value
            for key, value in summary_row.items()
        }

        cursor.execute(
            """
            SELECT donation_type, COUNT(*) AS donation_count,
                COALESCE(SUM(donation_amount), 0) AS total_amount
            FROM donations
            GROUP BY donation_type
            ORDER BY donation_type
            """
        )
        donation_types = [
            {**row, 'total_amount': float(row['total_amount'])}
            for row in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT adoption_id, child_id, child_name, adopter_name, adopter_contact,
                status, submitted_at, adoption_date
            FROM v_adoption_report
            ORDER BY submitted_at DESC, adoption_id DESC
            """
        )
        adoptions = cursor.fetchall()

        cursor.execute(
            """
            SELECT donation_id, donor_id, donor_name, donation_type,
                donation_amount, donation_date
            FROM v_donation_report
            ORDER BY donation_date DESC, donation_id DESC
            """
        )
        donations = [
            {**row, 'donation_amount': float(row['donation_amount']) if row['donation_amount'] is not None else None}
            for row in cursor.fetchall()
        ]
        return jsonify({
            'summary': summary_data,
            'donations_by_type': donation_types,
            'adoptions': adoptions,
            'donations': donations,
        })
    except mysql.connector.Error as error:
        app.logger.exception('Could not load database reports')
        return jsonify({'message': f'Could not load reports: {error.msg}'}), 500


@app.route('/api/records/<table_name>', methods=['GET', 'POST'])
def api_records(table_name):
    config = api_table_config(table_name)
    if config is None:
        return jsonify({'message': 'Unknown table.'}), 404

    if request.method == 'GET':
        if not session.get('user_id'):
            return jsonify({'message': 'Sign in to view database records.'}), 401
        role = current_user_role()
        if role is None:
            return jsonify({'message': 'Your account is no longer available. Sign in again.'}), 401
        if table_name == 'adoption':
            if role == 'admin':
                cursor.execute(
                    "SELECT adoption_id, child_id, adopter_name, adopter_contact, "
                    "adoption_date, status, submitted_at, version FROM `adoption`"
                )
            else:
                cursor.execute(
                    "SELECT adoption_id, child_id, status, submitted_at, version FROM `adoption`"
                )
        else:
            cursor.execute(f"SELECT * FROM `{table_name}`")
        return jsonify(redact_private_fields(table_name, cursor.fetchall(), role))

    permission_error = require_admin()
    if permission_error:
        return permission_error

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Send record fields as a JSON object.'}), 400

    allowed_columns = set(config['columns'])
    extra_fields = set(data) - allowed_columns - {'donor_name', 'donor_email'}
    if extra_fields:
        return jsonify({'message': f"Unknown field(s): {', '.join(sorted(extra_fields))}"}), 400

    for field in config['required']:
        value = data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            return jsonify({'message': f'{field} is required.'}), 400

    validation_error = validate_record_data(
        table_name,
        data,
        [field for field in config['columns'] if field in data],
    )
    if validation_error:
        return jsonify({'message': validation_error}), 400

    if table_name == 'adoption' and data.get('status', 'approved') == 'approved' and not data.get('adoption_date'):
        return jsonify({'message': 'An adoption date is required when marking a record approved.'}), 400

    if table_name == 'donations' and not data.get('donor_id') and not (
        isinstance(data.get('donor_name'), str) and data['donor_name'].strip()
    ):
        return jsonify({'message': 'Choose a donor or enter a donor name.'}), 400
    if table_name == 'donations':
        donor_name = data.get('donor_name')
        donor_email = data.get('donor_email')
        if donor_name is not None and (not isinstance(donor_name, str) or len(donor_name.strip()) > 20):
            return jsonify({'message': 'Donor name must be 20 characters or fewer.'}), 400
        if donor_email is not None and (
            not isinstance(donor_email, str)
            or len(donor_email) > 20
            or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', donor_email)
        ):
            return jsonify({'message': 'Enter a valid donor email of 20 characters or fewer.'}), 400

    try:
        begin_write_transaction()
        if table_name == 'adoption' and data.get('status', 'approved') == 'approved' and data.get('child_id') is not None:
            cursor.execute(
                "SELECT child_id FROM children WHERE child_id = %s FOR UPDATE",
                (data['child_id'],),
            )
            if not cursor.fetchone():
                rollback_write_transaction()
                return jsonify({'message': 'Child record not found.'}), 400
            cursor.execute(
                "SELECT adoption_id FROM adoption WHERE child_id = %s AND status = 'approved' LIMIT 1",
                (data['child_id'],),
            )
            if cursor.fetchone():
                rollback_write_transaction()
                return jsonify({'message': 'This child already has an approved adoption record.'}), 409

        if table_name == 'donations' and data.get('donor_id'):
            cursor.execute("SELECT donor_id FROM donors WHERE donor_id = %s FOR UPDATE", (data['donor_id'],))
            if not cursor.fetchone():
                rollback_write_transaction()
                return jsonify({'message': 'Selected donor does not exist.'}), 400

        fields = [field for field in config['columns'] if field in data]
        values = [data[field] for field in fields]
        if table_name == 'donations' and not data.get('donor_id'):
            donor_name = data['donor_name'].strip()
            cursor.execute("SELECT donor_id FROM donors WHERE name = %s LIMIT 1", (donor_name,))
            donor = cursor.fetchone()
            if donor:
                donor_id = donor['donor_id']
            else:
                donor_email = data.get('donor_email')
                cursor.execute(
                    "INSERT INTO donors (name, email) VALUES (%s, %s)",
                    (donor_name, donor_email or None),
                )
                donor_id = cursor.lastrowid
            fields.insert(0, 'donor_id')
            values.insert(0, donor_id)

        if not fields:
            rollback_write_transaction()
            return jsonify({'message': 'No fields were provided.'}), 400

        columns_sql = ', '.join(f"`{field}`" for field in fields)
        placeholders = ', '.join(['%s'] * len(fields))
        cursor.execute(
            f"INSERT INTO `{table_name}` ({columns_sql}) VALUES ({placeholders})",
            tuple(values),
        )
        db.commit()
        return jsonify({
            'message': 'Record created successfully.',
            'id': cursor.lastrowid if cursor.lastrowid else data.get(config['primary_key']),
            'version': 1,
        }), 201
    except mysql.connector.Error as error:
        rollback_write_transaction()
        app.logger.exception('Could not create a %s record', table_name)
        status = 409 if error.errno in (1062, 1452, 3819) else 400
        return jsonify({'message': f'Database could not save this record: {error.msg}'}), status


@app.route('/api/records/<table_name>/<int:record_id>', methods=['PUT', 'DELETE'])
def api_record(table_name, record_id):
    config = api_table_config(table_name)
    if config is None:
        return jsonify({'message': 'Unknown table.'}), 404
    permission_error = require_admin()
    if permission_error:
        return permission_error
    primary_key = config['primary_key']
    if request.method == 'DELETE':
        expected_version = request.args.get('version', type=int)
        if expected_version is None or expected_version < 1:
            return jsonify({'message': 'Reload the record before deleting it.'}), 428
        try:
            begin_write_transaction()
            cursor.execute(
                f"DELETE FROM `{table_name}` WHERE `{primary_key}` = %s AND version = %s",
                (record_id, expected_version),
            )
            if cursor.rowcount == 0:
                rollback_write_transaction()
                return jsonify({'message': 'This record changed after you loaded it. Refresh the data before deleting.'}), 409
            db.commit()
            return jsonify({'message': 'Record deleted successfully.'})
        except mysql.connector.Error as error:
            rollback_write_transaction()
            app.logger.exception('Could not delete a %s record', table_name)
            status = 409 if error.errno in (1451, 1452, 3819) else 400
            return jsonify({'message': f'Database could not delete this record: {error.msg}'}), status

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Send fields to update as a JSON object.'}), 400

    expected_version = data.get('_version')
    if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
        return jsonify({'message': 'Reload the record before saving your changes.'}), 428

    allowed_columns = set(config['columns']) - {primary_key}
    extra_fields = set(data) - allowed_columns - {'_version'}
    if extra_fields:
        return jsonify({'message': f"Unknown field(s): {', '.join(sorted(extra_fields))}"}), 400

    fields = [field for field in config['columns'] if field in data]
    if not fields:
        return jsonify({'message': 'Provide at least one field to update.'}), 400
    for field in config['required']:
        value = data.get(field)
        if field in fields and (value is None or (isinstance(value, str) and not value.strip())):
            return jsonify({'message': f'{field} is required.'}), 400
    if table_name == 'donations' and 'donor_id' in fields and data['donor_id'] in (None, ''):
        return jsonify({'message': 'donor_id is required for a donation.'}), 400
    validation_error = validate_record_data(table_name, data, fields)
    if validation_error:
        return jsonify({'message': validation_error}), 400

    try:
        begin_write_transaction()
        cursor.execute(
            f"SELECT version FROM `{table_name}` WHERE `{primary_key}` = %s FOR UPDATE",
            (record_id,),
        )
        existing = cursor.fetchone()
        if not existing:
            rollback_write_transaction()
            return jsonify({'message': 'Record not found.'}), 404
        if existing['version'] != expected_version:
            rollback_write_transaction()
            return jsonify({'message': 'This record was changed by someone else. Reload it and reapply your changes.'}), 409

        if table_name == 'adoption':
            cursor.execute(
                "SELECT status, adoption_date, child_id FROM adoption WHERE adoption_id = %s",
                (record_id,),
            )
            existing_adoption = cursor.fetchone()
            new_status = data.get('status', existing_adoption['status'])
            new_date = data.get('adoption_date', existing_adoption['adoption_date'])
            if new_status == 'approved' and not new_date:
                rollback_write_transaction()
                return jsonify({'message': 'An adoption date is required when marking a record approved.'}), 400
            child_id = data.get('child_id', existing_adoption.get('child_id'))
            if new_status == 'approved' and child_id is not None:
                cursor.execute(
                    "SELECT child_id FROM children WHERE child_id = %s FOR UPDATE",
                    (child_id,),
                )
                if not cursor.fetchone():
                    rollback_write_transaction()
                    return jsonify({'message': 'Child record not found.'}), 400
                cursor.execute(
                    "SELECT adoption_id FROM adoption "
                    "WHERE child_id = %s AND status = 'approved' AND adoption_id != %s LIMIT 1",
                    (child_id, record_id),
                )
                if cursor.fetchone():
                    rollback_write_transaction()
                    return jsonify({'message': 'This child already has an approved adoption record.'}), 409
            if new_status != 'approved' and 'adoption_date' not in data:
                data['adoption_date'] = None
                fields.append('adoption_date')

        assignments = ', '.join(f"`{field}` = %s" for field in fields)
        values = [data[field] for field in fields]
        values.extend((record_id, expected_version))
        cursor.execute(
            f"UPDATE `{table_name}` SET {assignments}, version = version + 1 "
            f"WHERE `{primary_key}` = %s AND version = %s",
            tuple(values),
        )
        if cursor.rowcount == 0:
            rollback_write_transaction()
            return jsonify({'message': 'This record was changed by someone else. Reload it and reapply your changes.'}), 409
        db.commit()
        return jsonify({'message': 'Record updated successfully.', 'version': expected_version + 1})
    except mysql.connector.Error as error:
        rollback_write_transaction()
        app.logger.exception('Could not update a %s record', table_name)
        status = 409 if error.errno in (1062, 1452, 3819) else 400
        return jsonify({'message': f'Database could not update this record: {error.msg}'}), status


@app.route('/api/session')
def api_session():
    role = current_user_role()

    return jsonify({
        'authenticated': role is not None,
        'is_admin': role == 'admin',
        'full_name': session.get('full_name'),
    })


@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'message': 'Signed out.'})


@app.route('/api/adoption-inquiries', methods=['POST'])
def create_adoption_inquiry():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Send adoption inquiry details as a JSON object.'}), 400

    adopter_name = data.get('adopter_name')
    adopter_contact = data.get('adopter_contact')
    child_id = data.get('child_id')
    if not isinstance(adopter_name, str) or not adopter_name.strip():
        return jsonify({'message': 'Please enter your full name.'}), 400
    adopter_name = adopter_name.strip()
    if len(adopter_name) > 20:
        return jsonify({'message': 'Name must be 20 characters or fewer.'}), 400
    if not isinstance(adopter_contact, str) or not adopter_contact.strip():
        return jsonify({'message': 'Please enter a phone number so our team can contact you.'}), 400
    adopter_contact = adopter_contact.strip()
    if len(adopter_contact) > 15 or not re.fullmatch(r'[+0-9().\-\s]{7,15}', adopter_contact):
        return jsonify({'message': 'Enter a valid phone number (up to 15 characters).'}), 400

    if child_id in ('', None):
        child_id = None
    else:
        if isinstance(child_id, bool):
            return jsonify({'message': 'Child ID must be a number or left blank.'}), 400
        try:
            child_id = int(child_id)
        except (TypeError, ValueError):
            return jsonify({'message': 'Child ID must be a number or left blank.'}), 400

    try:
        begin_write_transaction()
        if child_id is not None:
            cursor.execute(
                "SELECT child_id FROM children WHERE child_id = %s AND Status = 'Active' FOR UPDATE",
                (child_id,),
            )
            if not cursor.fetchone():
                rollback_write_transaction()
                return jsonify({'message': 'That child ID is not available for an inquiry.'}), 400
        cursor.execute(
            "INSERT INTO adoption "
            "(child_id, adopter_name, adopter_contact, adoption_date, status) "
            "VALUES (%s, %s, %s, NULL, 'pending')",
            (child_id, adopter_name, adopter_contact),
        )
        db.commit()
        return jsonify({
            'message': 'Your adoption inquiry has been submitted. Our team will contact you.',
            'id': cursor.lastrowid,
        }), 201
    except mysql.connector.Error as error:
        rollback_write_transaction()
        app.logger.exception('Could not save an adoption inquiry')
        status = 409 if error.errno in (1062, 1452, 3819) else 400
        return jsonify({'message': f'Could not save your inquiry: {error.msg}'}), status


@app.route('/api/engagement-sessions', methods=['GET', 'POST'])
def engagement_sessions():
    if request.method == 'GET':
        permission_error = require_admin()
        if permission_error:
            return permission_error
        try:
            cursor.execute(
                "SELECT session_id, full_name, email, phone_number, engagement_type, preferred_date, "
                "plan_overview, submitted_at FROM engagement_sessions "
                "ORDER BY submitted_at DESC, session_id DESC"
            )
            return jsonify(cursor.fetchall())
        except mysql.connector.Error as error:
            app.logger.exception('Could not load engagement session requests')
            return jsonify({'message': f'Could not load session requests: {error.msg}'}), 500

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'message': 'Send session request details as a JSON object.'}), 400

    full_name = data.get('full_name')
    email = data.get('email')
    phone_number = data.get('phone_number')
    engagement_type = data.get('engagement_type')
    preferred_date = data.get('preferred_date')
    plan_overview = data.get('plan_overview', '')

    if not isinstance(full_name, str) or not full_name.strip():
        return jsonify({'message': 'Please enter your full name.'}), 400
    full_name = full_name.strip()
    if len(full_name) > 100:
        return jsonify({'message': 'Full name must be 100 characters or fewer.'}), 400
    if not isinstance(email, str) or len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email.strip()):
        return jsonify({'message': 'Enter a valid email address (up to 254 characters).'}), 400
    email = email.strip()
    if not isinstance(phone_number, str) or not phone_number.strip():
        return jsonify({'message': 'Please enter a phone number so our team can contact you.'}), 400
    phone_number = phone_number.strip()
    if (
        len(phone_number) > 20
        or not re.fullmatch(r'[+0-9().\-\s]{7,20}', phone_number)
        or sum(character.isdigit() for character in phone_number) < 7
    ):
        return jsonify({'message': 'Enter a valid phone number (up to 20 characters).'}), 400
    if engagement_type not in ('visit', 'workshop', 'volunteer'):
        return jsonify({'message': 'Choose a valid engagement type.'}), 400
    if not isinstance(preferred_date, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', preferred_date):
        return jsonify({'message': 'Choose a valid preferred date.'}), 400
    try:
        date.fromisoformat(preferred_date)
    except ValueError:
        return jsonify({'message': 'Choose a valid preferred date.'}), 400
    if not isinstance(plan_overview, str):
        return jsonify({'message': 'Plan overview must be text.'}), 400
    plan_overview = plan_overview.strip()
    if len(plan_overview) > 2000:
        return jsonify({'message': 'Plan overview must be 2,000 characters or fewer.'}), 400

    try:
        begin_write_transaction()
        cursor.execute(
            "INSERT INTO engagement_sessions "
            "(full_name, email, phone_number, engagement_type, preferred_date, plan_overview) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (full_name, email, phone_number, engagement_type, preferred_date, plan_overview or None),
        )
        session_id = cursor.lastrowid
        db.commit()
        return jsonify({
            'message': 'Your session request has been submitted. Our team will contact you.',
            'id': session_id,
        }), 201
    except mysql.connector.Error as error:
        rollback_write_transaction()
        app.logger.exception('Could not save an engagement session request')
        return jsonify({'message': f'Could not save your session request: {error.msg}'}), 400


def valid_email(email):
    return len(email) <= 50 and re.fullmatch(
        r"[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*@[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*\.[A-Za-z]{2,}",
        email,
    ) is not None


def password_validation_error(password):
    if len(password) > 20:
        return "Password must be 20 characters or fewer."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"[0-9]", password):
        return "Password must include at least one digit."
    if not re.search(r"[^A-Za-z0-9\s]", password):
        return "Password must include at least one special character."
    return None


def hash_password(password):
    return generate_password_hash(password, method='pbkdf2:sha256:600000')


def is_password_hash(stored_password):
    return (
        isinstance(stored_password, str)
        and stored_password.startswith('pbkdf2:sha256:')
        and stored_password.count('$') == 2
        and len(stored_password) > 50
    )


# --- Register route ---
@app.route('/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request. Send registration details as JSON.'}), 400

    full_name_value = data.get('full_name', '')
    email_value = data.get('email', '')
    password_value = data.get('password', '')
    full_name = full_name_value.strip() if isinstance(full_name_value, str) else ''
    email = email_value.strip() if isinstance(email_value, str) else ''
    password = password_value if isinstance(password_value, str) else ''

    if not full_name:
        return jsonify({'message': 'Please enter your full name.'}), 400
    if len(full_name) > 30:
        return jsonify({'message': 'Full name must be 30 characters or fewer.'}), 400
    if not any(character.isalpha() for character in full_name) or any(
        not (character.isalpha() or character == ' ') for character in full_name
    ):
        return jsonify({'message': 'Full name can contain letters and spaces only.'}), 400
    if not valid_email(email):
        return jsonify({'message': 'Enter a valid email address of 50 characters or fewer.'}), 400
    if not password.strip():
        return jsonify({'message': 'Please enter a password.'}), 400
    password_error = password_validation_error(password)
    if password_error:
        return jsonify({'message': password_error}), 400

    try:
        begin_write_transaction()
        cursor.execute("SELECT user_id FROM users WHERE email=%s FOR UPDATE", (email,))
        existing_user = cursor.fetchone()
        if existing_user:
            rollback_write_transaction()
            return jsonify({"message": "User already registered!"}), 400

        cursor.execute(
            "INSERT INTO users (full_name, email, password) VALUES (%s, %s, %s)",
            (full_name, email, hash_password(password)),
        )
        db.commit()
        return jsonify({"message": "Registration successful!"}), 201
    except mysql.connector.Error as error:
        rollback_write_transaction()
        app.logger.exception('Could not register user')
        if error.errno == 1062:
            return jsonify({"message": "User already registered!"}), 409
        return jsonify({"message": f"Could not register user: {error.msg}"}), 400

# --- Login route ---
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'message': 'Invalid request. Send login details as JSON.'}), 400

    email_value = data.get('email', '')
    password_value = data.get('password', '')
    email = email_value.strip() if isinstance(email_value, str) else ''
    password = password_value if isinstance(password_value, str) else ''

    if not valid_email(email):
        return jsonify({'message': 'Enter a valid email address of 50 characters or fewer.'}), 400
    if not password.strip():
        return jsonify({'message': 'Please enter your password.'}), 400

    cursor.execute(
        "SELECT user_id, full_name, email, role, password FROM users WHERE email=%s",
        (email,),
    )
    user = cursor.fetchone()

    if not user or not isinstance(user.get('password'), str):
        return jsonify({"message": "Invalid credentials"}), 401

    stored_password = user['password']
    password_is_hashed = is_password_hash(stored_password)
    if password_is_hashed:
        password_matches = check_password_hash(stored_password, password)
    else:
        password_matches = secrets.compare_digest(stored_password, password)
    if not password_matches:
        return jsonify({"message": "Invalid credentials"}), 401

    if not password_is_hashed:
        begin_write_transaction()
        cursor.execute(
            "UPDATE users SET password=%s WHERE user_id=%s AND password=%s",
            (hash_password(password), user['user_id'], stored_password),
        )
        if cursor.rowcount != 1:
            rollback_write_transaction()
            return jsonify({"message": "Could not securely update this account. Please try again."}), 500
        db.commit()

    session.clear()
    session['user_id'] = user['user_id']
    session['full_name'] = user['full_name']
    return jsonify({"message": "Login successful!", "role": user['role']})


# Run server
if __name__ == '__main__':
    app.run(debug=True, port=5000)
