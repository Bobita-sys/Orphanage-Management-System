ALTER TABLE children
    ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1;

ALTER TABLE adoption
    ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1;

ALTER TABLE donations
    ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1;

ALTER TABLE donors
    ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1;

ALTER TABLE health_records
    ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1;

ALTER TABLE staff
    ADD COLUMN version INT UNSIGNED NOT NULL DEFAULT 1;

ALTER TABLE children
    ADD CONSTRAINT chk_children_age_nonnegative CHECK (age IS NULL OR age >= 0);

ALTER TABLE adoption
    ADD CONSTRAINT chk_adoption_status_date CHECK (
        status <> 'approved' OR adoption_date IS NOT NULL
    );
