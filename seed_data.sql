-- ============================================
-- Railway Reservation System - Sample Data
-- ============================================

-- Insert Default Admin (password: admin123)
INSERT INTO admins (username, password_hash, full_name) VALUES
('admin', 'scrypt:32768:8:1$salt$hashedpassword', 'System Admin');

-- NOTE: The admin password hash above is a placeholder.
-- Run the app once and use the /setup-admin route to create a proper admin account.
-- Or use the seed_db() function in app.py

-- =====================
-- Sample Trains
-- =====================
INSERT INTO trains (train_number, train_name, source, destination, departure_time, arrival_time, sleeper_total, ac_total, general_total, sleeper_fare, ac_fare, general_fare, days_of_operation) VALUES
('12301', 'Rajdhani Express', 'New Delhi', 'Kolkata', '16:55', '09:55', 120, 60, 0, 850.00, 2150.00, 0.00, 'Daily'),
('12951', 'Mumbai Rajdhani', 'New Delhi', 'Mumbai', '16:35', '08:35', 100, 80, 0, 950.00, 2450.00, 0.00, 'Daily'),
('12002', 'Shatabdi Express', 'New Delhi', 'Bhopal', '06:15', '14:30', 0, 80, 150, 0.00, 1250.00, 550.00, 'Daily except Sun'),
('12627', 'Karnataka Express', 'New Delhi', 'Bangalore', '21:15', '06:40', 150, 60, 250, 750.00, 1950.00, 350.00, 'Daily'),
('12839', 'Chennai Mail', 'New Delhi', 'Chennai', '15:35', '07:05', 130, 50, 220, 800.00, 2100.00, 380.00, 'Daily'),
('12259', 'Duronto Express', 'Mumbai', 'New Delhi', '23:05', '16:25', 100, 70, 0, 900.00, 2350.00, 0.00, 'Mon, Wed, Fri'),
('12621', 'Tamil Nadu Express', 'Chennai', 'New Delhi', '22:00', '07:15', 140, 55, 240, 780.00, 2050.00, 360.00, 'Daily'),
('12431', 'Trivandrum Rajdhani', 'New Delhi', 'Trivandrum', '10:55', '05:15', 110, 65, 0, 1050.00, 2750.00, 0.00, 'Tue, Fri'),
('12723', 'Telangana Express', 'New Delhi', 'Hyderabad', '06:50', '05:45', 120, 50, 200, 650.00, 1750.00, 320.00, 'Daily'),
('12565', 'Bihar Sampark Kranti', 'New Delhi', 'Darbhanga', '14:15', '06:30', 130, 40, 260, 550.00, 1450.00, 280.00, 'Daily'),
('22691', 'Rajdhani Express', 'Bangalore', 'New Delhi', '20:00', '05:30', 100, 60, 0, 850.00, 2200.00, 0.00, 'Wed, Sat'),
('12903', 'Golden Temple Mail', 'Mumbai', 'Amritsar', '21:30', '05:00', 140, 50, 230, 600.00, 1600.00, 300.00, 'Daily');

-- =====================
-- Sample Users (password: user123 for all)
-- =====================
-- NOTE: These password hashes are placeholders.
-- Use the /register route to create actual user accounts.

-- Sample user data for reference:
-- Username: rahul_sharma, Email: rahul@example.com, Name: Rahul Sharma
-- Username: priya_patel, Email: priya@example.com, Name: Priya Patel
