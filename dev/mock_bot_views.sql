-- Data ilustrasi untuk pengembangan dan demo, berbentuk sama dengan view bot_* di server GEOSAT
-- (filament-office: database_extras/67_chatbot_readonly_user.sql). Bukan data client asli.
--
-- Nomor uji:
--   6281234567890  dua akun, total 4 kapal (uji gabungan akun, pilih kapal, sensor ada/tidak ada, data lama)
--   6281111111111  satu akun, satu kapal (uji kapal tunggal dan akses lintas akun)
--   628120000000x  sepuluh nomor uji beban (TC-17)
-- Untuk demo dari WhatsApp asli, tambahkan nomor penguji (format 62...) ke bot_accounts, contoh di bagian bawah.

CREATE DATABASE IF NOT EXISTS mygeosat CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE mygeosat;

CREATE TABLE bot_accounts (
    member_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    no_wa VARCHAR(20) NOT NULL,
    INDEX (no_wa)
);

CREATE TABLE bot_vessels (
    member_id INT NOT NULL,
    mobile_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    lat DECIMAL(10,7),
    lon DECIMAL(10,7),
    speed_knot DECIMAL(8,2),
    heading DECIMAL(6,2),
    reported_at_wib DATETIME,
    status VARCHAR(20),
    has_sensor TINYINT(1) NOT NULL DEFAULT 0,
    fuel_tank_capacity_l INT,
    INDEX (member_id)
);

CREATE TABLE bot_sensor_log (
    mobile_id INT NOT NULL,
    received_at_utc DATETIME NOT NULL,
    received_at_wib DATETIME NOT NULL,
    rpm1 INT,
    rpm2 INT,
    fuel_volume_l DECIMAL(10,2),
    fuel_temp DECIMAL(6,2),
    box_temp DECIMAL(6,2),
    ambient_temp DECIMAL(6,2),
    humidity DECIMAL(6,2),
    voltage_v DECIMAL(6,2),
    voltage_source VARCHAR(10),
    current_a DECIMAL(6,2),
    INDEX (mobile_id, received_at_utc)
);

INSERT INTO bot_accounts (member_id, name, no_wa) VALUES
    (1, 'PT Bahari Contoh', '6281234567890'),
    (2, 'PT Bahari Contoh Cabang', '6281234567890'),
    (3, 'CV Mutiara Contoh', '6281111111111'),
    -- 10 pengirim untuk uji beban TC-17, semua melihat kapal akun 1
    (1, 'Uji Beban', '6281200000000'), (1, 'Uji Beban', '6281200000001'), (1, 'Uji Beban', '6281200000002'),
    (1, 'Uji Beban', '6281200000003'), (1, 'Uji Beban', '6281200000004'), (1, 'Uji Beban', '6281200000005'),
    (1, 'Uji Beban', '6281200000006'), (1, 'Uji Beban', '6281200000007'), (1, 'Uji Beban', '6281200000008'),
    (1, 'Uji Beban', '6281200000009');

-- Waktu dibuat relatif terhadap saat container pertama kali dijalankan, dalam jam dinding WIB.
SET @now_wib = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

INSERT INTO bot_vessels VALUES
    (1, 101, 'KM Bahari Jaya',    -6.0523400, 106.8123400, 7.50, 85.00,  @now_wib - INTERVAL 20 MINUTE, 'on', 1, 1500),
    (1, 102, 'KM Samudra Indah',  -5.9812000, 106.9045500, 0.20, 12.00,  @now_wib - INTERVAL 35 MINUTE, 'on', 1, 2000),
    (1, 103, 'KM Laut Biru',      -7.1201000, 112.7802000, 9.10, 270.00, @now_wib - INTERVAL 50 MINUTE, 'on', 0, NULL),
    (2, 104, 'KM Nusantara',      -5.1302000, 119.3801000, 0.00, 0.00,   @now_wib - INTERVAL 2 DAY,     'on', 0, NULL),
    (3, 201, 'KM Mutiara Timur',  -8.6501000, 115.2102000, 5.40, 140.00, @now_wib - INTERVAL 15 MINUTE, 'on', 1, 1200);

INSERT INTO bot_sensor_log
    (mobile_id, received_at_utc, received_at_wib, rpm1, rpm2, fuel_volume_l, fuel_temp, box_temp, ambient_temp,
     humidity, voltage_v, voltage_source, current_a)
VALUES
    (101, UTC_TIMESTAMP() - INTERVAL 80 MINUTE, @now_wib - INTERVAL 80 MINUTE, 1230, 1225, 860, 30, 37, 40, 70, 12.5, 'eksternal', 1.1),
    (101, UTC_TIMESTAMP() - INTERVAL 20 MINUTE, @now_wib - INTERVAL 20 MINUTE, 1250, 1240, 820, 31, 38, 41, 71, 12.6, 'eksternal', 1.2),
    (102, UTC_TIMESTAMP() - INTERVAL 35 MINUTE, @now_wib - INTERVAL 35 MINUTE, 900, NULL, 1430, NULL, 36, NULL, NULL, 3.9, 'internal', NULL),
    (201, UTC_TIMESTAMP() - INTERVAL 15 MINUTE, @now_wib - INTERVAL 15 MINUTE, 1100, 1090, 640, 29, 35, 39, 68, 12.4, 'eksternal', 1.0);

-- Contoh menambahkan nomor penguji sebagai pemilik akun 1:
-- INSERT INTO bot_accounts (member_id, name, no_wa) VALUES (1, 'Penguji', '62812xxxxxxxx');

CREATE USER IF NOT EXISTS 'chatbot_ro'@'%' IDENTIFIED BY 'dev_only_password';
GRANT SELECT ON mygeosat.bot_accounts TO 'chatbot_ro'@'%';
GRANT SELECT ON mygeosat.bot_vessels TO 'chatbot_ro'@'%';
GRANT SELECT ON mygeosat.bot_sensor_log TO 'chatbot_ro'@'%';
