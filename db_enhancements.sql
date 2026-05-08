-- ============================================================
-- Railway Reservation System — Advanced PostgreSQL Enhancements
-- Run AFTER schema.sql and seed data have been loaded.
-- ============================================================

-- =============================================
-- 1. NORMALIZATION: Stations Reference Table
-- =============================================
CREATE TABLE IF NOT EXISTS stations (
    id SERIAL PRIMARY KEY,
    station_code VARCHAR(10) UNIQUE NOT NULL,
    station_name VARCHAR(100) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL DEFAULT 'India',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_stations_name ON stations(station_name);
CREATE INDEX IF NOT EXISTS idx_stations_city ON stations(city);

-- Ensure trains table has station foreign key columns
DO $$ BEGIN
    ALTER TABLE trains ADD COLUMN IF NOT EXISTS source_id INTEGER REFERENCES stations(id);
    ALTER TABLE trains ADD COLUMN IF NOT EXISTS destination_id INTEGER REFERENCES stations(id);
EXCEPTION WHEN duplicate_column THEN NULL;
END $$;

-- Seed stations
INSERT INTO stations (station_code, station_name, city, state) VALUES
('NDLS','New Delhi','New Delhi','Delhi'),
('BCT','Mumbai Central','Mumbai','Maharashtra'),
('CSMT','Chhatrapati Shivaji Terminus','Mumbai','Maharashtra'),
('MAS','Chennai Central','Chennai','Tamil Nadu'),
('HWH','Howrah Junction','Kolkata','West Bengal'),
('SBC','KSR Bengaluru','Bangalore','Karnataka'),
('SC','Secunderabad Junction','Hyderabad','Telangana'),
('JP','Jaipur Junction','Jaipur','Rajasthan'),
('LKO','Charbagh','Lucknow','Uttar Pradesh'),
('ADI','Ahmedabad Junction','Ahmedabad','Gujarat'),
('PUNE','Pune Junction','Pune','Maharashtra'),
('TVC','Trivandrum Central','Trivandrum','Kerala'),
('ERS','Ernakulam Junction','Kochi','Kerala'),
('GHY','Guwahati','Guwahati','Assam'),
('ASR','Amritsar Junction','Amritsar','Punjab'),
('BPL','Bhopal Junction','Bhopal','Madhya Pradesh'),
('DBG','Darbhanga Junction','Darbhanga','Bihar'),
('JHS','Jhansi Junction','Jhansi','Uttar Pradesh'),
('MAO','Madgaon','Goa','Goa'),
('IDR','Indore Junction','Indore','Madhya Pradesh'),
('MAQ','Mangalore Central','Mangalore','Karnataka'),
('CBE','Coimbatore Junction','Coimbatore','Tamil Nadu'),
('CAPE','Kanyakumari','Kanyakumari','Tamil Nadu')
ON CONFLICT (station_code) DO NOTHING;

-- =============================================
-- 2. AUDIT LOG TABLE
-- =============================================
CREATE TABLE IF NOT EXISTS booking_audit_log (
    id SERIAL PRIMARY KEY,
    booking_id INTEGER NOT NULL,
    pnr VARCHAR(10),
    old_status VARCHAR(20),
    new_status VARCHAR(20),
    changed_by VARCHAR(50) DEFAULT 'system',
    change_reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_audit_booking ON booking_audit_log(booking_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON booking_audit_log(created_at);

-- =============================================
-- 3. ADDITIONAL INDEXES FOR PERFORMANCE
-- =============================================
CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings(status);
CREATE INDEX IF NOT EXISTS idx_bookings_journey_date ON bookings(journey_date);
CREATE INDEX IF NOT EXISTS idx_bookings_date_status ON bookings(journey_date, status);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(payment_status);
CREATE INDEX IF NOT EXISTS idx_trains_active ON trains(is_active);
CREATE INDEX IF NOT EXISTS idx_bookings_booking_date ON bookings(booking_date);

-- =============================================
-- 4. ADDITIONAL CONSTRAINTS
-- =============================================
DO $$ BEGIN
    ALTER TABLE bookings ADD CONSTRAINT chk_num_passengers CHECK (num_passengers >= 1);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    ALTER TABLE bookings ADD CONSTRAINT chk_total_fare CHECK (total_fare > 0);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    ALTER TABLE payments ADD CONSTRAINT chk_amount CHECK (amount >= 0);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    ALTER TABLE trains ADD CONSTRAINT chk_sleeper_fare CHECK (sleeper_fare >= 0);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    ALTER TABLE trains ADD CONSTRAINT chk_ac_fare CHECK (ac_fare >= 0);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    ALTER TABLE trains ADD CONSTRAINT chk_general_fare CHECK (general_fare >= 0);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- Add updated_at columns
DO $$ BEGIN
    ALTER TABLE bookings ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
EXCEPTION WHEN duplicate_column THEN NULL;
END $$;

DO $$ BEGIN
    ALTER TABLE trains ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
EXCEPTION WHEN duplicate_column THEN NULL;
END $$;

-- =============================================
-- 5. SQL FUNCTIONS
-- =============================================

-- 5a. Function: Calculate Fare
CREATE OR REPLACE FUNCTION fn_calculate_fare(
    p_train_id INTEGER,
    p_class VARCHAR,
    p_num_passengers INTEGER
) RETURNS DECIMAL(10,2) AS $$
DECLARE
    v_fare DECIMAL(10,2);
BEGIN
    IF p_class = 'Sleeper' THEN
        SELECT sleeper_fare INTO v_fare FROM trains WHERE id = p_train_id;
    ELSIF p_class = 'AC' THEN
        SELECT ac_fare INTO v_fare FROM trains WHERE id = p_train_id;
    ELSIF p_class = 'General' THEN
        SELECT general_fare INTO v_fare FROM trains WHERE id = p_train_id;
    ELSE
        RAISE EXCEPTION 'Invalid class: %', p_class;
    END IF;

    IF v_fare IS NULL THEN
        RAISE EXCEPTION 'Train not found with id: %', p_train_id;
    END IF;

    RETURN v_fare * p_num_passengers;
END;
$$ LANGUAGE plpgsql;

-- 5b. Function: Generate unique PNR
CREATE OR REPLACE FUNCTION fn_generate_pnr()
RETURNS VARCHAR(10) AS $$
DECLARE
    v_pnr VARCHAR(10);
    v_exists BOOLEAN;
BEGIN
    LOOP
        -- Generate 10-digit random PNR
        v_pnr := LPAD(FLOOR(RANDOM() * 10000000000)::BIGINT::TEXT, 10, '0');
        -- Check uniqueness using subquery
        SELECT EXISTS(SELECT 1 FROM bookings WHERE pnr = v_pnr) INTO v_exists;
        EXIT WHEN NOT v_exists;
    END LOOP;
    RETURN v_pnr;
END;
$$ LANGUAGE plpgsql;

-- 5c. Function: Check Seat Availability (uses subquery)
CREATE OR REPLACE FUNCTION fn_check_seat_availability(
    p_train_id INTEGER,
    p_journey_date DATE,
    p_class VARCHAR
) RETURNS INTEGER AS $$
DECLARE
    v_total INTEGER;
    v_booked INTEGER;
BEGIN
    -- Get total seats for the class
    IF p_class = 'Sleeper' THEN
        SELECT sleeper_total INTO v_total FROM trains WHERE id = p_train_id AND is_active = TRUE;
    ELSIF p_class = 'AC' THEN
        SELECT ac_total INTO v_total FROM trains WHERE id = p_train_id AND is_active = TRUE;
    ELSIF p_class = 'General' THEN
        SELECT general_total INTO v_total FROM trains WHERE id = p_train_id AND is_active = TRUE;
    ELSE
        RETURN 0;
    END IF;

    IF v_total IS NULL THEN
        RETURN 0;
    END IF;

    -- Subquery to get booked count
    SELECT COALESCE(
        (SELECT SUM(num_passengers) FROM bookings
         WHERE train_id = p_train_id
           AND journey_date = p_journey_date
           AND class = p_class
           AND status = 'Confirmed'),
        0
    ) INTO v_booked;

    RETURN v_total - v_booked;
END;
$$ LANGUAGE plpgsql;

-- 5d. Function: Train Occupancy Rate
CREATE OR REPLACE FUNCTION fn_get_train_occupancy_rate(
    p_train_id INTEGER,
    p_journey_date DATE
) RETURNS DECIMAL(5,2) AS $$
DECLARE
    v_total_seats INTEGER;
    v_booked_seats INTEGER;
BEGIN
    SELECT (sleeper_total + ac_total + general_total)
    INTO v_total_seats FROM trains WHERE id = p_train_id;

    IF v_total_seats IS NULL OR v_total_seats = 0 THEN
        RETURN 0;
    END IF;

    SELECT COALESCE(SUM(num_passengers), 0)
    INTO v_booked_seats
    FROM bookings
    WHERE train_id = p_train_id
      AND journey_date = p_journey_date
      AND status = 'Confirmed';

    RETURN ROUND((v_booked_seats::DECIMAL / v_total_seats) * 100, 2);
END;
$$ LANGUAGE plpgsql;

-- =============================================
-- 6. STORED PROCEDURES
-- =============================================

-- 6a. Procedure: Book Ticket (full transactional booking)
CREATE OR REPLACE FUNCTION sp_book_ticket(
    p_user_id INTEGER,
    p_train_id INTEGER,
    p_journey_date DATE,
    p_class VARCHAR,
    p_num_passengers INTEGER,
    p_passenger_names TEXT[],
    p_passenger_ages INTEGER[],
    p_passenger_genders TEXT[],
    p_passenger_bogeys TEXT[],
    p_passenger_seats TEXT[],
    p_payment_method VARCHAR DEFAULT 'Online'
) RETURNS TABLE(booking_id INTEGER, pnr VARCHAR, total_fare DECIMAL, txn_id VARCHAR) AS $$
DECLARE
    v_pnr VARCHAR(10);
    v_fare DECIMAL(10,2);
    v_booking_id INTEGER;
    v_txn_id VARCHAR(20);
    v_avail INTEGER;
    i INTEGER;
BEGIN
    -- Step 1: Check seat availability using our function
    v_avail := fn_check_seat_availability(p_train_id, p_journey_date, p_class);
    IF v_avail < p_num_passengers THEN
        RAISE EXCEPTION 'Only % seats available in % class. Requested: %', v_avail, p_class, p_num_passengers;
    END IF;

    -- Step 2: Calculate fare using our function
    v_fare := fn_calculate_fare(p_train_id, p_class, p_num_passengers);

    -- Step 3: Generate unique PNR using our function
    v_pnr := fn_generate_pnr();

    -- Step 4: Generate transaction ID
    v_txn_id := 'TXN' || UPPER(SUBSTRING(MD5(RANDOM()::TEXT || CLOCK_TIMESTAMP()::TEXT) FROM 1 FOR 12));

    -- Step 5: Insert booking
    INSERT INTO bookings (pnr, user_id, train_id, journey_date, class, num_passengers, total_fare, status)
    VALUES (v_pnr, p_user_id, p_train_id, p_journey_date, p_class, p_num_passengers, v_fare, 'Confirmed')
    RETURNING id INTO v_booking_id;

    -- Step 6: Insert passengers
    FOR i IN 1..p_num_passengers LOOP
        INSERT INTO passengers (booking_id, name, age, gender, bogey_number, seat_number, train_id, journey_date, class)
        VALUES (v_booking_id, p_passenger_names[i], p_passenger_ages[i],
                p_passenger_genders[i], p_passenger_bogeys[i], p_passenger_seats[i],
                p_train_id, p_journey_date, p_class);
    END LOOP;

    -- Step 7: Insert payment
    INSERT INTO payments (booking_id, amount, payment_method, payment_status, transaction_id)
    VALUES (v_booking_id, v_fare, p_payment_method, 'Success', v_txn_id);

    -- Return results
    RETURN QUERY SELECT v_booking_id, v_pnr, v_fare, v_txn_id;
END;
$$ LANGUAGE plpgsql;

-- 6b. Procedure: Cancel Ticket
CREATE OR REPLACE FUNCTION sp_cancel_ticket(
    p_booking_id INTEGER,
    p_cancelled_by VARCHAR DEFAULT 'user'
) RETURNS TABLE(success BOOLEAN, message TEXT, refund_amount DECIMAL) AS $$
DECLARE
    v_booking RECORD;
    v_amount DECIMAL(10,2);
BEGIN
    -- Check booking exists and is confirmed
    SELECT b.id, b.pnr, b.status, b.total_fare,
           (b.journey_date + t.departure_time) AS departure_timestamp
    INTO v_booking
    FROM bookings b
    JOIN trains t ON b.train_id = t.id
    WHERE b.id = p_booking_id AND b.status = 'Confirmed';

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'Booking not found or already cancelled'::TEXT, 0::DECIMAL;
        RETURN;
    END IF;

    -- Calculate refund amount based on time remaining
    IF p_cancelled_by = 'admin' THEN
        v_amount := v_booking.total_fare;
    ELSE
        IF CURRENT_TIMESTAMP >= v_booking.departure_timestamp - INTERVAL '12 hours' THEN
            v_amount := 0;
        ELSIF CURRENT_TIMESTAMP >= v_booking.departure_timestamp - INTERVAL '24 hours' THEN
            v_amount := v_booking.total_fare * 0.50;
        ELSE
            v_amount := v_booking.total_fare * 0.90;
        END IF;
    END IF;

    -- Update booking status
    UPDATE bookings SET status = 'Cancelled', cancelled_by = p_cancelled_by, updated_at = CURRENT_TIMESTAMP
    WHERE id = p_booking_id;

    -- Update payment status to Refunded (or Partially Refunded/No Refund)
    UPDATE payments SET payment_status = 'Refunded', amount = v_amount
    WHERE booking_id = p_booking_id;

    -- Log to audit
    INSERT INTO booking_audit_log (booking_id, pnr, old_status, new_status, changed_by, change_reason)
    VALUES (p_booking_id, v_booking.pnr, 'Confirmed', 'Cancelled', p_cancelled_by, 'Ticket cancellation (Refund: ' || v_amount || ')');

    RETURN QUERY SELECT TRUE, ('Booking PNR ' || v_booking.pnr || ' cancelled successfully. Refund Amount: ₹' || v_amount)::TEXT, v_amount;
END;
$$ LANGUAGE plpgsql;

-- 6c. Procedure: Admin Add Train
CREATE OR REPLACE FUNCTION sp_admin_add_train(
    p_train_number VARCHAR,
    p_train_name VARCHAR,
    p_source_id INTEGER,
    p_destination_id INTEGER,
    p_departure_time TIME,
    p_arrival_time TIME,
    p_ac_coaches INTEGER DEFAULT 2,
    p_ac_seats_per_coach INTEGER DEFAULT 48,
    p_sleeper_coaches INTEGER DEFAULT 5,
    p_sleeper_seats_per_coach INTEGER DEFAULT 72,
    p_general_coaches INTEGER DEFAULT 3,
    p_general_seats_per_coach INTEGER DEFAULT 90,
    p_sleeper_fare DECIMAL DEFAULT 500,
    p_ac_fare DECIMAL DEFAULT 1200,
    p_general_fare DECIMAL DEFAULT 250,
    p_days_of_operation VARCHAR DEFAULT 'Daily'
) RETURNS TABLE(train_id INTEGER, message TEXT) AS $$
DECLARE
    v_train_id INTEGER;
    v_source_code VARCHAR;
    v_dest_code VARCHAR;
BEGIN
    -- Get station codes for the strings
    SELECT station_code INTO v_source_code FROM stations WHERE id = p_source_id;
    SELECT station_code INTO v_dest_code FROM stations WHERE id = p_destination_id;

    -- Validate inputs
    IF p_train_number IS NULL OR LENGTH(TRIM(p_train_number)) = 0 THEN
        RAISE EXCEPTION 'Train number is required';
    END IF;
    IF p_source_id = p_destination_id THEN
        RAISE EXCEPTION 'Source and destination cannot be the same';
    END IF;

    INSERT INTO trains (train_number, train_name, source, destination, source_id, destination_id, departure_time, arrival_time,
                        ac_coaches, ac_seats_per_coach, sleeper_coaches, sleeper_seats_per_coach, general_coaches, general_seats_per_coach,
                        sleeper_fare, ac_fare, general_fare, days_of_operation)
    VALUES (p_train_number, p_train_name, v_source_code, v_dest_code, p_source_id, p_destination_id, p_departure_time, p_arrival_time,
            p_ac_coaches, p_ac_seats_per_coach, p_sleeper_coaches, p_sleeper_seats_per_coach, p_general_coaches, p_general_seats_per_coach,
            p_sleeper_fare, p_ac_fare, p_general_fare, p_days_of_operation)
    RETURNING id INTO v_train_id;

    RETURN QUERY SELECT v_train_id, ('Train ' || p_train_name || ' added successfully')::TEXT;
END;
$$ LANGUAGE plpgsql;

-- =============================================
-- 7. TRIGGERS
-- =============================================

-- 7a. Trigger: Log booking creation to audit
CREATE OR REPLACE FUNCTION trg_fn_log_booking_insert()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO booking_audit_log (booking_id, pnr, old_status, new_status, changed_by, change_reason)
    VALUES (NEW.id, NEW.pnr, NULL, NEW.status, 'system', 'New booking created');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_after_booking_insert ON bookings;
CREATE TRIGGER trg_after_booking_insert
    AFTER INSERT ON bookings
    FOR EACH ROW
    EXECUTE FUNCTION trg_fn_log_booking_insert();

-- 7b. Trigger: Log booking status changes and auto-update payment
CREATE OR REPLACE FUNCTION trg_fn_log_booking_status_change()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.status IS DISTINCT FROM NEW.status THEN
        -- Log the status change
        INSERT INTO booking_audit_log (booking_id, pnr, old_status, new_status, changed_by, change_reason)
        VALUES (NEW.id, NEW.pnr, OLD.status, NEW.status, 'trigger', 'Status changed from ' || OLD.status || ' to ' || NEW.status);

        -- Auto-update payment status when booking is cancelled
        IF NEW.status = 'Cancelled' AND OLD.status = 'Confirmed' THEN
            UPDATE payments SET payment_status = 'Refunded'
            WHERE booking_id = NEW.id AND payment_status = 'Success';
        END IF;

        -- Update the updated_at timestamp
        NEW.updated_at := CURRENT_TIMESTAMP;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_after_booking_status_change ON bookings;
CREATE TRIGGER trg_after_booking_status_change
    BEFORE UPDATE ON bookings
    FOR EACH ROW
    EXECUTE FUNCTION trg_fn_log_booking_status_change();

-- 7c. Trigger: Validate seat availability before booking insert
CREATE OR REPLACE FUNCTION trg_fn_validate_booking()
RETURNS TRIGGER AS $$
DECLARE
    v_available INTEGER;
BEGIN
    v_available := fn_check_seat_availability(NEW.train_id, NEW.journey_date, NEW.class);
    IF v_available < NEW.num_passengers THEN
        RAISE EXCEPTION 'Cannot book: only % seats available in % class for this date', v_available, NEW.class;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_validate_booking_before_insert ON bookings;
CREATE TRIGGER trg_validate_booking_before_insert
    BEFORE INSERT ON bookings
    FOR EACH ROW
    EXECUTE FUNCTION trg_fn_validate_booking();

-- =============================================
-- 8. VIEWS
-- =============================================

-- 8a. View: Booking Summary (INNER JOINs across 4 tables)
CREATE OR REPLACE VIEW vw_booking_summary AS
SELECT
    b.id AS booking_id,
    b.pnr,
    u.full_name AS passenger_name,
    u.email AS passenger_email,
    u.phone AS passenger_phone,
    t.train_number,
    t.train_name,
    t.source,
    t.destination,
    t.departure_time,
    t.arrival_time,
    b.journey_date,
    b.class,
    b.num_passengers,
    b.total_fare,
    b.status,
    b.booking_date,
    p.payment_status,
    p.transaction_id,
    p.payment_method
FROM bookings b
INNER JOIN users u ON b.user_id = u.id
INNER JOIN trains t ON b.train_id = t.id
LEFT JOIN payments p ON b.id = p.booking_id;

-- 8b. View: Passenger Booking History (LEFT JOIN for full detail)
CREATE OR REPLACE VIEW vw_passenger_booking_history AS
SELECT
    u.id AS user_id,
    u.full_name,
    u.username,
    b.pnr,
    b.journey_date,
    b.class,
    b.status AS booking_status,
    t.train_name,
    t.train_number,
    t.source,
    t.destination,
    ps.name AS passenger_name,
    ps.age AS passenger_age,
    ps.gender AS passenger_gender,
    ps.bogey_number,
    ps.seat_number,
    b.total_fare,
    b.booking_date
FROM users u
LEFT JOIN bookings b ON u.id = b.user_id
LEFT JOIN trains t ON b.train_id = t.id
LEFT JOIN passengers ps ON b.id = ps.booking_id
ORDER BY b.booking_date DESC;

-- 8c. View: Monthly Revenue Report (GROUP BY + aggregations)
CREATE OR REPLACE VIEW vw_monthly_revenue_report AS
SELECT
    EXTRACT(YEAR FROM b.booking_date)::INTEGER AS booking_year,
    EXTRACT(MONTH FROM b.booking_date)::INTEGER AS booking_month,
    TO_CHAR(b.booking_date, 'Month YYYY') AS month_label,
    COUNT(*) AS total_bookings,
    COUNT(*) FILTER (WHERE b.status = 'Confirmed') AS confirmed_bookings,
    COUNT(*) FILTER (WHERE b.status = 'Cancelled') AS cancelled_bookings,
    COALESCE(SUM(b.total_fare) FILTER (WHERE b.status = 'Confirmed'), 0) AS total_revenue,
    COALESCE(AVG(b.total_fare) FILTER (WHERE b.status = 'Confirmed'), 0) AS avg_fare,
    COALESCE(SUM(b.num_passengers) FILTER (WHERE b.status = 'Confirmed'), 0) AS total_passengers
FROM bookings b
GROUP BY
    EXTRACT(YEAR FROM b.booking_date),
    EXTRACT(MONTH FROM b.booking_date),
    TO_CHAR(b.booking_date, 'Month YYYY')
ORDER BY booking_year DESC, booking_month DESC;

-- 8d. View: Train Occupancy (per train per date)
CREATE OR REPLACE VIEW vw_train_occupancy AS
SELECT
    t.id AS train_id,
    t.train_number,
    t.train_name,
    t.source,
    t.destination,
    b.journey_date,
    (t.sleeper_total + t.ac_total + t.general_total) AS total_seats,
    COALESCE(SUM(b.num_passengers) FILTER (WHERE b.status = 'Confirmed'), 0) AS booked_seats,
    CASE
        WHEN (t.sleeper_total + t.ac_total + t.general_total) > 0
        THEN ROUND(
            (COALESCE(SUM(b.num_passengers) FILTER (WHERE b.status = 'Confirmed'), 0)::DECIMAL /
            (t.sleeper_total + t.ac_total + t.general_total)) * 100, 2)
        ELSE 0
    END AS occupancy_pct
FROM trains t
LEFT JOIN bookings b ON t.id = b.train_id
GROUP BY t.id, t.train_number, t.train_name, t.source, t.destination,
         t.sleeper_total, t.ac_total, t.general_total, b.journey_date
ORDER BY occupancy_pct DESC;

-- 8e. View: Daily Booking Report
CREATE OR REPLACE VIEW vw_daily_booking_report AS
SELECT
    b.booking_date::DATE AS report_date,
    COUNT(*) AS total_bookings,
    COUNT(*) FILTER (WHERE b.status = 'Confirmed') AS confirmed,
    COUNT(*) FILTER (WHERE b.status = 'Cancelled') AS cancelled,
    COALESCE(SUM(b.total_fare) FILTER (WHERE b.status = 'Confirmed'), 0) AS daily_revenue,
    COALESCE(SUM(b.num_passengers) FILTER (WHERE b.status = 'Confirmed'), 0) AS daily_passengers
FROM bookings b
GROUP BY b.booking_date::DATE
ORDER BY report_date DESC;

-- =============================================
-- 9. REPORT FUNCTIONS (for Admin module)
-- =============================================

-- 9a. Most Booked Trains
CREATE OR REPLACE FUNCTION fn_report_most_booked_trains(p_limit INTEGER DEFAULT 10)
RETURNS TABLE(
    train_id INTEGER, train_number VARCHAR, train_name VARCHAR,
    source VARCHAR, destination VARCHAR,
    total_bookings BIGINT, total_passengers BIGINT, total_revenue DECIMAL
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        t.id, t.train_number, t.train_name, t.source, t.destination,
        COUNT(b.id) AS total_bookings,
        COALESCE(SUM(b.num_passengers), 0) AS total_passengers,
        COALESCE(SUM(b.total_fare), 0)::DECIMAL AS total_revenue
    FROM trains t
    INNER JOIN bookings b ON t.id = b.train_id
    WHERE b.status = 'Confirmed'
    GROUP BY t.id, t.train_number, t.train_name, t.source, t.destination
    HAVING COUNT(b.id) > 0
    ORDER BY total_bookings DESC
    LIMIT p_limit;
END;
$$ LANGUAGE plpgsql;

-- 9b. Daily Bookings for a specific date
CREATE OR REPLACE FUNCTION fn_report_daily_bookings(p_date DATE DEFAULT CURRENT_DATE)
RETURNS TABLE(
    booking_id INTEGER, pnr VARCHAR, user_name VARCHAR, train_name VARCHAR,
    train_number VARCHAR, class VARCHAR, num_passengers INTEGER,
    total_fare DECIMAL, status VARCHAR, booking_time TIMESTAMP
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        b.id, b.pnr, u.full_name, t.train_name, t.train_number,
        b.class, b.num_passengers, b.total_fare, b.status, b.booking_date
    FROM bookings b
    INNER JOIN users u ON b.user_id = u.id
    INNER JOIN trains t ON b.train_id = t.id
    WHERE b.booking_date::DATE = p_date
    ORDER BY b.booking_date DESC;
END;
$$ LANGUAGE plpgsql;

-- 9c. Monthly Revenue
CREATE OR REPLACE FUNCTION fn_report_monthly_revenue(
    p_year INTEGER DEFAULT EXTRACT(YEAR FROM CURRENT_DATE)::INTEGER,
    p_month INTEGER DEFAULT EXTRACT(MONTH FROM CURRENT_DATE)::INTEGER
) RETURNS TABLE(
    class VARCHAR, booking_count BIGINT, passenger_count BIGINT,
    revenue DECIMAL, avg_fare DECIMAL
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        b.class,
        COUNT(*) AS booking_count,
        COALESCE(SUM(b.num_passengers), 0) AS passenger_count,
        COALESCE(SUM(b.total_fare), 0)::DECIMAL AS revenue,
        COALESCE(AVG(b.total_fare), 0)::DECIMAL AS avg_fare
    FROM bookings b
    WHERE EXTRACT(YEAR FROM b.booking_date) = p_year
      AND EXTRACT(MONTH FROM b.booking_date) = p_month
      AND b.status = 'Confirmed'
    GROUP BY b.class
    ORDER BY revenue DESC;
END;
$$ LANGUAGE plpgsql;

-- 9d. Cancellation Report
CREATE OR REPLACE FUNCTION fn_report_cancellations(
    p_start_date DATE DEFAULT (CURRENT_DATE - INTERVAL '30 days')::DATE,
    p_end_date DATE DEFAULT CURRENT_DATE
) RETURNS TABLE(
    booking_id INTEGER, pnr VARCHAR, user_name VARCHAR, train_name VARCHAR,
    class VARCHAR, total_fare DECIMAL, booking_date TIMESTAMP,
    cancellation_date TIMESTAMP
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        b.id, b.pnr, u.full_name, t.train_name,
        b.class, b.total_fare, b.booking_date,
        al.created_at AS cancellation_date
    FROM bookings b
    INNER JOIN users u ON b.user_id = u.id
    INNER JOIN trains t ON b.train_id = t.id
    LEFT JOIN booking_audit_log al ON b.id = al.booking_id AND al.new_status = 'Cancelled'
    WHERE b.status = 'Cancelled'
      AND b.booking_date::DATE BETWEEN p_start_date AND p_end_date
    ORDER BY al.created_at DESC;
END;
$$ LANGUAGE plpgsql;

-- 9e. Passenger Count Per Train
CREATE OR REPLACE FUNCTION fn_report_passenger_count_per_train()
RETURNS TABLE(
    train_id INTEGER, train_number VARCHAR, train_name VARCHAR,
    source VARCHAR, destination VARCHAR,
    total_passengers BIGINT, confirmed_bookings BIGINT,
    cancelled_bookings BIGINT, cancellation_rate DECIMAL
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        t.id, t.train_number, t.train_name, t.source, t.destination,
        COALESCE(SUM(b.num_passengers) FILTER (WHERE b.status = 'Confirmed'), 0) AS total_passengers,
        COUNT(*) FILTER (WHERE b.status = 'Confirmed') AS confirmed_bookings,
        COUNT(*) FILTER (WHERE b.status = 'Cancelled') AS cancelled_bookings,
        CASE WHEN COUNT(*) > 0
            THEN ROUND((COUNT(*) FILTER (WHERE b.status = 'Cancelled')::DECIMAL / COUNT(*)) * 100, 2)
            ELSE 0
        END AS cancellation_rate
    FROM trains t
    LEFT JOIN bookings b ON t.id = b.train_id
    GROUP BY t.id, t.train_number, t.train_name, t.source, t.destination
    ORDER BY total_passengers DESC;
END;
$$ LANGUAGE plpgsql;

-- ============================================================
-- INSTALLATION COMPLETE
-- All functions, procedures, triggers, views, and tables are
-- now active in the railway_db database.
-- ============================================================
