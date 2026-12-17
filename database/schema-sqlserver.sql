
-- ---------- 1. Përdoruesit (klientët dhe administratori) ----------
CREATE TABLE users (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    full_name      NVARCHAR(100) NOT NULL,
    email          NVARCHAR(150) NOT NULL UNIQUE,
    password_hash  NVARCHAR(255) NOT NULL,      -- fjalëkalimi ruhet i hash-uar, kurrë si tekst i thjeshtë
    phone          NVARCHAR(30)  NULL,
    role           NVARCHAR(10)  NOT NULL DEFAULT 'CLIENT'
                   CHECK (role IN ('CLIENT', 'ADMIN')),
    created_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);

-- ---------- 2. Kategoritë e veturave ----------
CREATE TABLE categories (
    id           INT IDENTITY(1,1) PRIMARY KEY,
    name         NVARCHAR(50)  NOT NULL UNIQUE,  -- Ekonomike, Kompakte, SUV ...
    description  NVARCHAR(200) NULL              -- shpjegim i shkurtër që shfaqet në aplikacion
);

-- ---------- 3. Lokacionet (ku merret dhe kthehet vetura) ----------
CREATE TABLE locations (
    id       INT IDENTITY(1,1) PRIMARY KEY,
    name     NVARCHAR(100) NOT NULL,              -- p.sh. Zyra Qendrore, Aeroporti
    city     NVARCHAR(60)  NOT NULL,
    address  NVARCHAR(200) NULL,
    phone    NVARCHAR(30)  NULL
);

-- ---------- 4. Veturat ----------
CREATE TABLE cars (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    category_id    INT           NOT NULL REFERENCES categories(id),
    location_id    INT           NOT NULL REFERENCES locations(id),   -- ku ndodhet vetura
    brand          NVARCHAR(50)  NOT NULL,
    model          NVARCHAR(50)  NOT NULL,
    year           SMALLINT      NOT NULL CHECK (year BETWEEN 1990 AND 2100),
    transmission   NVARCHAR(10)  NOT NULL CHECK (transmission IN ('MANUAL', 'AUTOMATIC')),
    seats          TINYINT       NOT NULL CHECK (seats BETWEEN 2 AND 9),
    price_per_day  DECIMAL(8,2)  NOT NULL CHECK (price_per_day > 0),
    image_url      NVARCHAR(500) NULL,           -- fotoja e veturës (opsionale)
    status         NVARCHAR(12)  NOT NULL DEFAULT 'AVAILABLE'
                   CHECK (status IN ('AVAILABLE', 'MAINTENANCE'))
);

-- ---------- 5. Rezervimet ----------
CREATE TABLE reservations (
    id           INT IDENTITY(1,1) PRIMARY KEY,
    user_id      INT           NOT NULL REFERENCES users(id),
    car_id       INT           NOT NULL REFERENCES cars(id),
    start_date   DATE          NOT NULL,
    end_date     DATE          NOT NULL,
    total_price  DECIMAL(10,2) NOT NULL CHECK (total_price >= 0),
    status       NVARCHAR(10)  NOT NULL DEFAULT 'PENDING'
                 CHECK (status IN ('PENDING', 'CONFIRMED', 'CANCELLED')),
    created_at   DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT ck_dates CHECK (end_date > start_date)
);
GO

-- E njëjta veturë nuk mund të rezervohet dy herë në data që mbivendosen.
CREATE TRIGGER trg_no_overlap ON reservations
AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN reservations r
          ON r.car_id = i.car_id
         AND r.id <> i.id
         AND r.status <> 'CANCELLED'
         AND i.status <> 'CANCELLED'
         AND r.start_date < i.end_date
         AND i.start_date < r.end_date
    )
    BEGIN
        RAISERROR (N'Vetura është e rezervuar në këtë periudhë.', 16, 1);
        ROLLBACK TRANSACTION;
    END
END;
GO

-- ---------- 6. Preferencat e përdoruesit (përdoren nga AI) ----------
-- Një përdorues ka më së shumti një rresht preferencash (lidhje 1:1).
CREATE TABLE user_preferences (
    user_id                INT          PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    max_budget_per_day     DECIMAL(8,2) NULL CHECK (max_budget_per_day > 0),
    preferred_category_id  INT          NULL REFERENCES categories(id),
    transmission           NVARCHAR(10) NULL CHECK (transmission IN ('MANUAL', 'AUTOMATIC')),
    min_seats              TINYINT      NULL CHECK (min_seats BETWEEN 2 AND 9),
    updated_at             DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME()
);
GO
