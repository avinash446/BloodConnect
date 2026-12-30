CREATE DATABASE IF NOT EXISTS bloodconnect CHARACTER SET utf8mb4;
USE bloodconnect;

CREATE TABLE IF NOT EXISTS users (
  user_id       INT AUTO_INCREMENT PRIMARY KEY,
  role          VARCHAR(15)  NOT NULL,              -- donor | requester | hospital | admin
  full_name     VARCHAR(100) NOT NULL,
  email         VARCHAR(120) NOT NULL UNIQUE,
  phone         VARCHAR(15)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  city          VARCHAR(100) NOT NULL,
  status        VARCHAR(15)  NOT NULL DEFAULT 'active',   -- active | pending | blocked
  created_at    DATETIME     NOT NULL,
  last_login    DATETIME     NULL
);

CREATE TABLE IF NOT EXISTS donor_profiles (
  user_id       INT PRIMARY KEY,
  age           INT NOT NULL,
  gender        VARCHAR(10) NOT NULL,
  blood_group   VARCHAR(5)  NOT NULL,
  area          VARCHAR(100) NULL,
  availability  TINYINT NOT NULL DEFAULT 1,
  last_donation DATE NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS hospital_profiles (
  user_id       INT PRIMARY KEY,
  org_name      VARCHAR(150) NOT NULL,
  org_type      VARCHAR(20)  NOT NULL,              -- Hospital | Blood Bank
  license_no    VARCHAR(60)  NOT NULL,
  address       VARCHAR(255) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blood_requests (
  request_id     INT AUTO_INCREMENT PRIMARY KEY,
  requester_id   INT NULL,
  patient_name   VARCHAR(100) NOT NULL,
  blood_group    VARCHAR(5)   NOT NULL,
  units_required INT NOT NULL,
  hospital_name  VARCHAR(150) NOT NULL,
  city           VARCHAR(100) NOT NULL,
  contact_phone  VARCHAR(15)  NOT NULL,
  needed_by      DATE NOT NULL,
  urgency        VARCHAR(10)  NOT NULL DEFAULT 'Normal',
  note           VARCHAR(500) NULL,
  status         VARCHAR(15)  NOT NULL DEFAULT 'Pending',
  fulfilled_by   INT NULL,
  created_at     DATETIME NOT NULL,
  FOREIGN KEY (requester_id) REFERENCES users(user_id) ON DELETE SET NULL,
  FOREIGN KEY (fulfilled_by) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS request_responses (
  response_id INT AUTO_INCREMENT PRIMARY KEY,
  request_id  INT NOT NULL,
  donor_id    INT NOT NULL,
  message     VARCHAR(300) NULL,
  created_at  DATETIME NOT NULL,
  UNIQUE KEY uniq_response (request_id, donor_id),
  FOREIGN KEY (request_id) REFERENCES blood_requests(request_id) ON DELETE CASCADE,
  FOREIGN KEY (donor_id)   REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blood_stock (
  stock_id    INT AUTO_INCREMENT PRIMARY KEY,
  hospital_id INT NOT NULL,
  blood_group VARCHAR(5) NOT NULL,
  units       INT NOT NULL DEFAULT 0,
  updated_at  DATETIME NOT NULL,
  UNIQUE KEY uniq_stock (hospital_id, blood_group),
  FOREIGN KEY (hospital_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS donations (
  donation_id INT AUTO_INCREMENT PRIMARY KEY,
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
  email       VARCHAR(120) PRIMARY KEY,
  code_hash   VARCHAR(64)  NOT NULL,
  payload     TEXT         NOT NULL,
  attempts    INT          NOT NULL DEFAULT 0,
  expires_at  DATETIME     NOT NULL,
  last_sent   DATETIME     NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
  notification_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT NOT NULL,
  title      VARCHAR(150) NOT NULL,
  body       VARCHAR(400) NOT NULL,
  link       VARCHAR(200) NULL,
  is_read    TINYINT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL,
  INDEX idx_notif_user (user_id, is_read),
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS app_settings (
  skey   VARCHAR(60) PRIMARY KEY,
  svalue VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS donation_details (
  donation_id    INT PRIMARY KEY,
  place          VARCHAR(150) NOT NULL,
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
