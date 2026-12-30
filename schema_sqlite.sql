CREATE TABLE IF NOT EXISTS users (
  user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
  role          TEXT  NOT NULL,              
  full_name     TEXT NOT NULL,
  email         TEXT NOT NULL UNIQUE,
  phone         TEXT  NOT NULL,
  password_hash TEXT NOT NULL,
  city          TEXT NOT NULL,
  status        TEXT  NOT NULL DEFAULT 'active',   
  created_at    DATETIME     NOT NULL,
  last_login    DATETIME     NULL
);

CREATE TABLE IF NOT EXISTS donor_profiles (
  user_id       INT PRIMARY KEY,
  age           INT NOT NULL,
  gender        TEXT NOT NULL,
  blood_group   TEXT  NOT NULL,
  area          TEXT NULL,
  availability  INTEGER NOT NULL DEFAULT 1,
  last_donation DATE NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS hospital_profiles (
  user_id       INT PRIMARY KEY,
  org_name      TEXT NOT NULL,
  org_type      TEXT  NOT NULL,              
  license_no    TEXT  NOT NULL,
  address       TEXT NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blood_requests (
  request_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  requester_id   INT NULL,
  patient_name   TEXT NOT NULL,
  blood_group    TEXT   NOT NULL,
  units_required INT NOT NULL,
  hospital_name  TEXT NOT NULL,
  city           TEXT NOT NULL,
  contact_phone  TEXT  NOT NULL,
  needed_by      DATE NOT NULL,
  urgency        TEXT  NOT NULL DEFAULT 'Normal',
  note           TEXT NULL,
  status         TEXT  NOT NULL DEFAULT 'Pending',
  fulfilled_by   INT NULL,
  created_at     DATETIME NOT NULL,
  FOREIGN KEY (requester_id) REFERENCES users(user_id) ON DELETE SET NULL,
  FOREIGN KEY (fulfilled_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS request_responses (
  response_id INTEGER PRIMARY KEY AUTOINCREMENT,
  request_id  INT NOT NULL,
  donor_id    INT NOT NULL,
  message     TEXT NULL,
  created_at  DATETIME NOT NULL,
  UNIQUE (request_id, donor_id),
  FOREIGN KEY (request_id) REFERENCES blood_requests(request_id) ON DELETE CASCADE,
  FOREIGN KEY (donor_id)   REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blood_stock (
  stock_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  hospital_id INT NOT NULL,
  blood_group TEXT NOT NULL,
  units       INT NOT NULL DEFAULT 0,
  updated_at  DATETIME NOT NULL,
  UNIQUE (hospital_id, blood_group),
  FOREIGN KEY (hospital_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS donations (
  donation_id INTEGER PRIMARY KEY AUTOINCREMENT,
  donor_id    INT NOT NULL,
  hospital_id INT NULL,
  request_id  INT NULL,
  units       INT NOT NULL DEFAULT 1,
  donated_on  DATE NOT NULL,
  created_at  DATETIME NOT NULL,
  FOREIGN KEY (donor_id)    REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (hospital_id) REFERENCES users(user_id) ON DELETE SET NULL,
  FOREIGN KEY (request_id)  REFERENCES blood_requests(request_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS email_verifications (
  email       TEXT PRIMARY KEY,
  code_hash   TEXT NOT NULL,
  payload     TEXT NOT NULL,
  attempts    INTEGER NOT NULL DEFAULT 0,
  expires_at  DATETIME NOT NULL,
  last_sent   DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
  notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INT NOT NULL,
  title      TEXT NOT NULL,
  body       TEXT NOT NULL,
  link       TEXT NULL,
  is_read    INTEGER NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS app_settings (
  skey   TEXT PRIMARY KEY,
  svalue TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS donation_details (
  donation_id    INT PRIMARY KEY,
  place          TEXT NOT NULL,
  blood_group    VARCHAR(5) NOT NULL,
  cert_issued_at DATETIME NULL,
  FOREIGN KEY (donation_id) REFERENCES donations(donation_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS request_ignores (
  user_id    INT NOT NULL,
  request_id INT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (user_id, request_id),
  FOREIGN KEY (user_id)    REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (request_id) REFERENCES blood_requests(request_id) ON DELETE CASCADE
)
