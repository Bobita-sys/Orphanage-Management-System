CREATE INDEX ix_adoption_child_id ON adoption (child_id);

ALTER TABLE adoption
    DROP INDEX id;
