CREATE OR REPLACE VIEW v_adoption_report AS
SELECT
    a.adoption_id,
    a.child_id,
    c.name AS child_name,
    a.adopter_name,
    a.adopter_contact,
    a.status,
    a.submitted_at,
    a.adoption_date
FROM adoption AS a
LEFT JOIN children AS c ON c.child_id = a.child_id;

CREATE OR REPLACE VIEW v_donation_report AS
SELECT
    d.donation_id,
    d.donor_id,
    donors.name AS donor_name,
    d.donation_type,
    d.donation_amount,
    d.donation_date
FROM donations AS d
LEFT JOIN donors ON donors.donor_id = d.donor_id;
