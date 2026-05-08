-- ============================================
-- Railway Reservation System - Database Schema
-- ============================================

-- Create database (run this separately if needed)
-- CREATE DATABASE railway_db;

-- Drop tables if they exist (for clean setup)
DROP TABLE IF EXISTS payments CASCADE;
DROP TABLE IF EXISTS passengers CASCADE;
DROP TABLE IF EXISTS bookings CASCADE;
DROP TABLE IF EXISTS trains CASCADE;
DROP TABLE IF EXISTS admins CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- =====================
-- 1. Users Table
-- =====================
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    phone VARCHAR(15),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================
-- 2. Admins Table
-- =====================
CREATE TABLE admins (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) DEFAULT 'Admin',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================
-- 3. Trains Table
-- =====================
CREATE TABLE trains (
    id SERIAL PRIMARY KEY,
    train_number VARCHAR(10) UNIQUE NOT NULL,
    train_name VARCHAR(100) NOT NULL,
    source VARCHAR(100) NOT NULL,
    destination VARCHAR(100) NOT NULL,
    departure_time TIME NOT NULL,
    arrival_time TIME NOT NULL,
    ac_coaches INTEGER DEFAULT 2,
    ac_seats_per_coach INTEGER DEFAULT 48,
    sleeper_coaches INTEGER DEFAULT 5,
    sleeper_seats_per_coach INTEGER DEFAULT 72,
    general_coaches INTEGER DEFAULT 3,
    general_seats_per_coach INTEGER DEFAULT 90,
    ac_total INTEGER GENERATED ALWAYS AS (ac_coaches * ac_seats_per_coach) STORED,
    sleeper_total INTEGER GENERATED ALWAYS AS (sleeper_coaches * sleeper_seats_per_coach) STORED,
    general_total INTEGER GENERATED ALWAYS AS (general_coaches * general_seats_per_coach) STORED,
    sleeper_fare DECIMAL(10,2) NOT NULL,
    ac_fare DECIMAL(10,2) NOT NULL,
    general_fare DECIMAL(10,2) NOT NULL,
    days_of_operation VARCHAR(100) DEFAULT 'Daily',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================
-- 4. Bookings Table
-- =====================
CREATE TABLE bookings (
    id SERIAL PRIMARY KEY,
    pnr VARCHAR(10) UNIQUE NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    train_id INTEGER REFERENCES trains(id) ON DELETE CASCADE,
    journey_date DATE NOT NULL,
    class VARCHAR(20) NOT NULL CHECK (class IN ('Sleeper', 'AC', 'General')),
    num_passengers INTEGER NOT NULL DEFAULT 1,
    total_fare DECIMAL(10,2) NOT NULL,
    status VARCHAR(20) DEFAULT 'Confirmed' CHECK (status IN ('Confirmed', 'Cancelled', 'Pending')),
    cancelled_by VARCHAR(20) DEFAULT 'user',
    booking_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================
-- 5. Passengers Table
-- =====================
CREATE TABLE passengers (
    id SERIAL PRIMARY KEY,
    booking_id INTEGER REFERENCES bookings(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    age INTEGER NOT NULL CHECK (age > 0 AND age < 150),
    gender VARCHAR(10) NOT NULL CHECK (gender IN ('Male', 'Female', 'Other')),
    bogey_number VARCHAR(10) NOT NULL,
    seat_number VARCHAR(10) NOT NULL,
    train_id INTEGER REFERENCES trains(id) ON DELETE CASCADE,
    journey_date DATE,
    class VARCHAR(20),
    CONSTRAINT unique_seat_booking UNIQUE(train_id, journey_date, class, bogey_number, seat_number)
);

-- =====================
-- 6. Payments Table
-- =====================
CREATE TABLE payments (
    id SERIAL PRIMARY KEY,
    booking_id INTEGER REFERENCES bookings(id) ON DELETE CASCADE,
    amount DECIMAL(10,2) NOT NULL,
    payment_method VARCHAR(50) DEFAULT 'Online',
    payment_status VARCHAR(20) DEFAULT 'Success' CHECK (payment_status IN ('Success', 'Failed', 'Pending', 'Refunded')),
    transaction_id VARCHAR(20) UNIQUE NOT NULL,
    payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================
-- Indexes for Performance
-- =====================
CREATE INDEX idx_trains_source_dest ON trains(source, destination);
CREATE INDEX idx_bookings_user ON bookings(user_id);
CREATE INDEX idx_bookings_train ON bookings(train_id);
CREATE INDEX idx_bookings_pnr ON bookings(pnr);
CREATE INDEX idx_passengers_booking ON passengers(booking_id);
