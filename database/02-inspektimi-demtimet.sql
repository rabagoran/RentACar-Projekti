-- =====================================================================
-- RentACar – Zgjerimi i bazës (Java 3+):
-- Inspektimi me foto (para marrjes / pas kthimit) dhe detektimi i dëmtimeve.
-- Ekzekutohet pas schema-sqlserver.sql. Mund të ekzekutohet disa herë pa problem.
-- =====================================================================

-- ---------- 1. Fusha shtesë te veturat ----------
IF COL_LENGTH('cars', 'description') IS NULL
    ALTER TABLE cars ADD description NVARCHAR(400) NULL;
IF COL_LENGTH('cars', 'fuel_type') IS NULL
    ALTER TABLE cars ADD fuel_type NVARCHAR(10) NOT NULL
        CONSTRAINT df_cars_fuel DEFAULT 'PETROL'
        CONSTRAINT ck_cars_fuel CHECK (fuel_type IN ('PETROL', 'DIESEL', 'HYBRID', 'ELECTRIC'));
IF COL_LENGTH('cars', 'plate_number') IS NULL
    ALTER TABLE cars ADD plate_number NVARCHAR(15) NULL;
IF COL_LENGTH('cars', 'deposit') IS NULL
    ALTER TABLE cars ADD deposit DECIMAL(8,2) NOT NULL CONSTRAINT df_cars_deposit DEFAULT 300;
GO

-- ---------- 2. Statuset e reja të rezervimit ----------
-- PENDING -> CONFIRMED -> ACTIVE (vetura u mor, u bë inspektimi i parë)
--         -> COMPLETED (vetura u kthye, u bë inspektimi i dytë)
DECLARE @ck SYSNAME = (
    SELECT cc.name FROM sys.check_constraints cc
    JOIN sys.columns c ON c.object_id = cc.parent_object_id AND c.column_id = cc.parent_column_id
    WHERE cc.parent_object_id = OBJECT_ID('reservations') AND c.name = 'status');
IF @ck IS NOT NULL AND @ck <> 'ck_reservations_status'
    EXEC ('ALTER TABLE reservations DROP CONSTRAINT ' + @ck);
IF OBJECT_ID('ck_reservations_status') IS NULL
    ALTER TABLE reservations ADD CONSTRAINT ck_reservations_status
        CHECK (status IN ('PENDING', 'CONFIRMED', 'ACTIVE', 'COMPLETED', 'CANCELLED'));

IF COL_LENGTH('reservations', 'pickup_location_id') IS NULL
    ALTER TABLE reservations ADD pickup_location_id INT NULL REFERENCES locations(id);
IF COL_LENGTH('reservations', 'damage_charge') IS NULL
    ALTER TABLE reservations ADD damage_charge DECIMAL(10,2) NOT NULL
        CONSTRAINT df_res_damage DEFAULT 0;
GO

-- ---------- 3. Inspektimet (një para marrjes, një pas kthimit) ----------
IF OBJECT_ID('inspections') IS NULL
CREATE TABLE inspections (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    reservation_id  INT           NOT NULL REFERENCES reservations(id),
    type            NVARCHAR(10)  NOT NULL CHECK (type IN ('PICKUP', 'RETURN')),
    performed_by    INT           NOT NULL REFERENCES users(id),     -- administratori/punonjësi
    mileage_km      INT           NULL CHECK (mileage_km >= 0),
    fuel_level      TINYINT       NULL CHECK (fuel_level BETWEEN 0 AND 100),
    notes           NVARCHAR(500) NULL,
    created_at      DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_inspection UNIQUE (reservation_id, type)
);
GO

-- ---------- 4. Fotot e inspektimit (4 kënde standarde) ----------
IF OBJECT_ID('inspection_photos') IS NULL
CREATE TABLE inspection_photos (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    inspection_id  INT           NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
    angle          NVARCHAR(10)  NOT NULL CHECK (angle IN ('FRONT', 'REAR', 'LEFT', 'RIGHT')),
    file_path      NVARCHAR(300) NOT NULL,
    CONSTRAINT uq_photo_angle UNIQUE (inspection_id, angle)
);
GO

-- ---------- 5. Dëmtimet e detektuara ----------
-- Çdo rresht është një zonë e ndryshuar që sistemi e gjeti duke krahasuar
-- foton e marrjes me foton e kthimit. Administratori e konfirmon ose e refuzon.
IF OBJECT_ID('damages') IS NULL
CREATE TABLE damages (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    reservation_id  INT           NOT NULL REFERENCES reservations(id),
    angle           NVARCHAR(10)  NOT NULL CHECK (angle IN ('FRONT', 'REAR', 'LEFT', 'RIGHT')),
    box_x           INT           NOT NULL,   -- kutia e dëmit në foton e kthimit (pixel)
    box_y           INT           NOT NULL,
    box_w           INT           NOT NULL,
    box_h           INT           NOT NULL,
    area_percent    DECIMAL(6,3)  NOT NULL,   -- sa % e fotos zë dëmi
    confidence      DECIMAL(4,3)  NOT NULL,   -- 0..1, sa i sigurt është algoritmi
    severity        NVARCHAR(10)  NOT NULL CHECK (severity IN ('MINOR', 'MODERATE', 'SEVERE')),
    damage_type     NVARCHAR(30)  NULL,       -- gërvishtje, gropë, xham i thyer ... (nga AI)
    ai_verdict      NVARCHAR(400) NULL,       -- shpjegimi i modelit AI (nëse përdoret)
    estimated_cost  DECIMAL(8,2)  NOT NULL,
    status          NVARCHAR(10)  NOT NULL DEFAULT 'DETECTED'
                    CHECK (status IN ('DETECTED', 'CONFIRMED', 'REJECTED')),
    reviewed_by     INT           NULL REFERENCES users(id),
    created_at      DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);
GO
