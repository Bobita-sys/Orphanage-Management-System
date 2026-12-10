ALTER TABLE adoption
    MODIFY COLUMN adoption_date DATE NULL,
    ADD COLUMN status ENUM('pending', 'approved', 'rejected')
        NOT NULL DEFAULT 'approved',
    ADD COLUMN submitted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;
