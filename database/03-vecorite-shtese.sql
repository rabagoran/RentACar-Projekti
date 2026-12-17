-- =====================================================================
-- RentACar – Zgjerimi i bazës (veçoritë shtesë):
--   1. Rivendosja e fjalëkalimit (password_resets)
--   2. Mesazhet nga formulari i kontaktit (contact_messages)
--   3. Përdoruesit aktivë / të bllokuar (users.is_active)
--   4. Veturat e çaktivizuara (status INACTIVE)
--   5. Vlerësimet dhe komentet e klientëve (reviews)
--   6. Mirëmbajtja e flotës: kilometrat, servisi, regjistrimi, sigurimi (maintenance_records)
-- Ekzekutohet pas 02-inspektimi-demtimet.sql. Mund të ekzekutohet disa herë pa problem.
-- =====================================================================

-- ---------- 1. Përdoruesit: aktiv / i bllokuar ----------
IF COL_LENGTH('users', 'is_active') IS NULL
    ALTER TABLE users ADD is_active BIT NOT NULL CONSTRAINT df_users_active DEFAULT 1;
GO

-- ---------- 2. Rivendosja e fjalëkalimit ----------
-- Token-i dërgohet me email; në bazë ruhet vetëm hash-i SHA-256 i tij.
IF OBJECT_ID('password_resets') IS NULL
CREATE TABLE password_resets (
    id          INT IDENTITY(1,1) PRIMARY KEY,
    user_id     INT          NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash  CHAR(64)     NOT NULL UNIQUE,
    expires_at  DATETIME2    NOT NULL,
    used_at     DATETIME2    NULL,
    created_at  DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- ---------- 3. Mesazhet e kontaktit ----------
IF OBJECT_ID('contact_messages') IS NULL
CREATE TABLE contact_messages (
    id          INT IDENTITY(1,1) PRIMARY KEY,
    name        NVARCHAR(100)  NOT NULL,
    email       NVARCHAR(150)  NOT NULL,
    subject     NVARCHAR(150)  NOT NULL,
    message     NVARCHAR(2000) NOT NULL,
    user_id     INT            NULL REFERENCES users(id) ON DELETE SET NULL,
    is_read     BIT            NOT NULL DEFAULT 0,
    created_at  DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- ---------- 4. Statusi i veturës: shtohet INACTIVE (jashtë flote, por me historikun e ruajtur) ----------
DECLARE @ck SYSNAME = (
    SELECT cc.name FROM sys.check_constraints cc
    JOIN sys.columns c ON c.object_id = cc.parent_object_id AND c.column_id = cc.parent_column_id
    WHERE cc.parent_object_id = OBJECT_ID('cars') AND c.name = 'status');
IF @ck IS NOT NULL AND @ck <> 'ck_cars_status'
    EXEC ('ALTER TABLE cars DROP CONSTRAINT ' + @ck);
IF OBJECT_ID('ck_cars_status') IS NULL
    ALTER TABLE cars ADD CONSTRAINT ck_cars_status CHECK (status IN ('AVAILABLE', 'MAINTENANCE', 'INACTIVE'));
GO

-- ---------- 5. Të dhënat e mirëmbajtjes te veturat ----------
IF COL_LENGTH('cars', 'mileage_km') IS NULL
    ALTER TABLE cars ADD mileage_km INT NULL CONSTRAINT ck_cars_mileage CHECK (mileage_km >= 0);
IF COL_LENGTH('cars', 'last_service_date') IS NULL
    ALTER TABLE cars ADD last_service_date DATE NULL;
IF COL_LENGTH('cars', 'last_service_km') IS NULL
    ALTER TABLE cars ADD last_service_km INT NULL;
IF COL_LENGTH('cars', 'service_interval_km') IS NULL
    ALTER TABLE cars ADD service_interval_km INT NOT NULL CONSTRAINT df_cars_interval DEFAULT 15000;
IF COL_LENGTH('cars', 'registration_expiry') IS NULL
    ALTER TABLE cars ADD registration_expiry DATE NULL;
IF COL_LENGTH('cars', 'insurance_expiry') IS NULL
    ALTER TABLE cars ADD insurance_expiry DATE NULL;
GO

-- ---------- 6. Historiku i mirëmbajtjes ----------
IF OBJECT_ID('maintenance_records') IS NULL
CREATE TABLE maintenance_records (
    id            INT IDENTITY(1,1) PRIMARY KEY,
    car_id        INT            NOT NULL REFERENCES cars(id) ON DELETE CASCADE,
    type          NVARCHAR(15)   NOT NULL
                  CHECK (type IN ('SERVICE', 'REPAIR', 'TIRES', 'REGISTRATION', 'INSURANCE', 'OTHER')),
    service_date  DATE           NOT NULL,
    mileage_km    INT            NULL CHECK (mileage_km >= 0),
    cost          DECIMAL(10,2)  NOT NULL DEFAULT 0 CHECK (cost >= 0),
    notes         NVARCHAR(500)  NULL,
    created_by    INT            NULL REFERENCES users(id),
    created_at    DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- ---------- 7. Vlerësimet e klientëve ----------
-- Një vlerësim për çdo rezervim të përfunduar (vetëm klienti që e ka marrë veturën).
IF OBJECT_ID('reviews') IS NULL
CREATE TABLE reviews (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    reservation_id  INT            NOT NULL UNIQUE REFERENCES reservations(id),
    car_id          INT            NOT NULL REFERENCES cars(id),
    user_id         INT            NOT NULL REFERENCES users(id),
    rating          TINYINT        NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment         NVARCHAR(1000) NULL,
    created_at      DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- ---------- 8. Kush e gjeti dëmin: OpenCV, modeli i trajnuar apo të dy ----------
IF COL_LENGTH('damages', 'detected_by') IS NULL
    ALTER TABLE damages ADD detected_by NVARCHAR(10) NOT NULL
        CONSTRAINT df_damages_detected_by DEFAULT 'OPENCV'
        CONSTRAINT ck_damages_detected_by CHECK (detected_by IN ('OPENCV', 'MODEL', 'BOTH'));
GO
