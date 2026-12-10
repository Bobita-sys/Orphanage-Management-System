ALTER TABLE users
    ADD COLUMN role ENUM('user', 'admin') NOT NULL DEFAULT 'user';

-- Replace the email below with the registered account that should be the admin.
UPDATE users
SET role = 'admin'
WHERE email = 'sonarbobita97@gmail.com';
