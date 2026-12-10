import mysql.connector
from server import cursor, db, hash_password, is_password_hash


def migrate_user_passwords():
    db.start_transaction(isolation_level='READ COMMITTED')
    cursor.execute("SELECT user_id, password FROM users FOR UPDATE")
    users = cursor.fetchall()
    updated_count = 0

    for user in users:
        stored_password = user['password']
        if not isinstance(stored_password, str):
            raise ValueError(f"User {user['user_id']} has a non-text password value.")
        if is_password_hash(stored_password):
            continue
        cursor.execute(
            "UPDATE users SET password=%s WHERE user_id=%s",
            (hash_password(stored_password), user['user_id']),
        )
        updated_count += 1

    db.commit()
    return updated_count


if __name__ == '__main__':
    try:
        updated_count = migrate_user_passwords()
        print(f"Converted {updated_count} legacy password(s) to PBKDF2 hashes.")
    except mysql.connector.Error:
        if db.in_transaction:
            db.rollback()
        raise
    finally:
        cursor.close()
        db.close()
