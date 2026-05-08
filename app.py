from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from io import BytesIO
import psycopg2
import psycopg2.extras
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import random
import string
import socket
from datetime import datetime, date
from config import DB_CONFIG, SECRET_KEY

app = Flask(__name__)
app.secret_key = SECRET_KEY

# ── Database Helper ──────────────────────────────────────────────
def get_db():
    conn = psycopg2.connect(**DB_CONFIG)
    return conn

def query_db(sql, args=(), one=False, commit=False):
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(sql, args)
    if commit:
        conn.commit()
        last_id = None
        try:
            last_id = cur.fetchone()
        except:
            pass
        cur.close()
        conn.close()
        return last_id
    rv = cur.fetchall()
    cur.close()
    conn.close()
    return (rv[0] if rv else None) if one else rv

# ── Auth Decorators ──────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login first.', 'warning')
            return redirect(url_for('login'))
        # Verify user still exists in database
        user = query_db("SELECT id FROM users WHERE id=%s", (session['user_id'],), one=True)
        if not user:
            session.clear()
            flash('Session expired. Please login again.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'admin_id' not in session:
            flash('Admin access required.', 'warning')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated

# ── Utility ──────────────────────────────────────────────────────
def generate_pnr():
    """Generate PNR using PostgreSQL function for guaranteed uniqueness."""
    try:
        result = query_db("SELECT fn_generate_pnr() AS pnr", one=True)
        if result:
            return result['pnr']
    except:
        pass
    return ''.join(random.choices(string.digits, k=10))

def generate_txn_id():
    return 'TXN' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))

def get_available_seats(train_id, journey_date, travel_class):
    """Check seat availability using PostgreSQL function (uses subquery internally)."""
    try:
        result = query_db(
            "SELECT fn_check_seat_availability(%s, %s, %s) AS available",
            (train_id, journey_date, travel_class), one=True
        )
        if result:
            return result['available']
    except:
        pass
    return 0

def get_bogey_seat_config(travel_class, train):
    """Generate bogey and seat layout based on explicit coach configuration."""
    bogeys = []
    if travel_class == 'AC':
        prefix = 'AC '
        coaches = train['ac_coaches']
        seats_per_bogey = train['ac_seats_per_coach']
    elif travel_class == 'Sleeper':
        prefix = 'SLC '
        coaches = train['sleeper_coaches']
        seats_per_bogey = train['sleeper_seats_per_coach']
    else:
        prefix = 'GEN '
        coaches = train['general_coaches']
        seats_per_bogey = train['general_seats_per_coach']

    for i in range(1, coaches + 1):
        bogey_name = f"{prefix}{i}"
        bogeys.append({'name': bogey_name, 'seats': seats_per_bogey})
    return bogeys

def get_booked_seats(train_id, journey_date, travel_class):
    """Return list of already-booked bogey+seat combos for a train/date/class."""
    rows = query_db(
        """SELECT p.bogey_number, p.seat_number FROM passengers p
           JOIN bookings b ON p.booking_id = b.id
           WHERE b.train_id=%s AND b.journey_date=%s AND b.class=%s AND b.status='Confirmed'""",
        (train_id, journey_date, travel_class)
    )
    return [{'bogey': r['bogey_number'], 'seat': r['seat_number']} for r in rows]

# ── Setup / Seed ─────────────────────────────────────────────────
@app.route('/setup-db')
def setup_db():
    try:
        conn = get_db()
        cur = conn.cursor()
        # Step 1: Run base schema
        with open('schema.sql', 'r') as f:
            cur.execute(f.read())
        conn.commit()
        # Step 2: Create default admin
        pw = generate_password_hash('admin123')
        cur.execute("INSERT INTO admins (username, password_hash, full_name) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    ('admin', pw, 'System Admin'))
        # Step 3: Seed trains — covering many major city pairs
        trains = [
            ('12301','Rajdhani Express','New Delhi','Kolkata','16:55','09:55',120,60,200,850,2150,300,'Daily'),
            ('12951','Mumbai Rajdhani','New Delhi','Mumbai','16:35','08:35',100,80,200,950,2450,350,'Daily'),
            ('12002','Shatabdi Express','New Delhi','Bhopal','06:15','14:30',100,80,150,600,1250,550,'Daily except Sun'),
            ('12627','Karnataka Express','New Delhi','Bangalore','21:15','06:40',150,60,250,750,1950,350,'Daily'),
            ('12839','Chennai Mail','New Delhi','Chennai','15:35','07:05',130,50,220,800,2100,380,'Daily'),
            ('12723','Telangana Express','New Delhi','Hyderabad','06:50','05:45',120,50,200,650,1750,320,'Daily'),
            ('12565','Bihar Sampark Kranti','New Delhi','Darbhanga','14:15','06:30',130,40,260,550,1450,280,'Daily'),
            ('12049','Gatimaan Express','New Delhi','Jhansi','08:10','12:00',0,90,160,0,1500,650,'Daily except Sun'),
            ('12015','Ajmer Shatabdi','New Delhi','Jaipur','06:05','10:30',0,80,160,0,950,450,'Daily'),
            ('12925','Paschim Express','New Delhi','Ahmedabad','11:25','05:40',140,50,220,680,1800,300,'Daily'),
            ('22109','Lucknow SF Express','New Delhi','Lucknow','15:15','21:30',120,60,200,350,950,180,'Daily'),
            ('12259','Duronto Express','Mumbai','New Delhi','23:05','16:25',100,70,0,900,2350,0,'Mon Wed Fri'),
            ('12621','Tamil Nadu Express','Chennai','New Delhi','22:00','07:15',140,55,240,780,2050,360,'Daily'),
            ('22691','Bangalore Rajdhani','Bangalore','New Delhi','20:00','05:30',100,60,0,850,2200,0,'Wed Sat'),
            ('12302','Kolkata Rajdhani','Kolkata','New Delhi','14:05','10:25',120,60,0,850,2150,0,'Daily'),
            ('12903','Golden Temple Mail','Mumbai','Amritsar','21:30','05:00',140,50,230,600,1600,300,'Daily'),
            ('11041','Chennai Express','Mumbai','Chennai','14:00','09:00',150,60,240,700,1850,320,'Daily'),
            ('11007','Deccan Express','Mumbai','Pune','07:15','10:30',0,60,180,0,350,150,'Daily'),
            ('12133','Mumbai SF Express','Mumbai','Bangalore','21:50','09:30',130,55,210,750,1900,340,'Daily'),
            ('16345','Netravati Express','Mumbai','Trivandrum','11:40','13:20',140,50,230,900,2300,420,'Daily'),
            ('12617','Mangala Express','Mumbai','Kolkata','08:05','08:35',130,50,220,850,2100,380,'Tue Thu Sun'),
            ('12779','Goa Express','Mumbai','Goa','23:00','11:30',120,50,200,400,1050,200,'Daily'),
            ('12107','Lucknow SF Express','Mumbai','Lucknow','18:45','12:10',130,55,220,650,1700,300,'Daily'),
            ('12657','Chennai Mail','Chennai','Mumbai','11:45','06:25',150,60,240,700,1850,320,'Daily'),
            ('12609','Chennai Express','Chennai','Bangalore','06:00','12:00',120,60,200,250,700,130,'Daily'),
            ('12841','Coromandel Express','Chennai','Kolkata','08:45','06:55',140,55,230,750,1950,350,'Daily'),
            ('12685','Chennai Mangalore SF','Chennai','Mangalore','21:30','10:15',120,50,200,400,1100,200,'Daily'),
            ('12695','Trivandrum SF','Chennai','Trivandrum','19:45','05:30',130,50,210,500,1300,250,'Daily'),
            ('12659','Gurudev Express','Chennai','Hyderabad','17:50','05:10',110,50,190,350,950,180,'Daily'),
            ('12610','Bangalore Express','Bangalore','Chennai','14:20','20:20',120,60,200,250,700,130,'Daily'),
            ('12725','Bangalore Hyderabad SF','Bangalore','Hyderabad','18:15','05:45',110,55,190,450,1200,220,'Daily'),
            ('16523','Bangalore Kolkata SF','Bangalore','Kolkata','20:00','13:30',140,50,230,900,2300,420,'Wed Sat'),
            ('12677','Bangalore Ernakulam SF','Bangalore','Kochi','20:15','05:35',120,50,200,350,950,180,'Daily'),
            ('12842','Coromandel Express','Kolkata','Chennai','14:50','12:00',140,55,230,750,1950,350,'Daily'),
            ('12345','Saraighat Express','Kolkata','Guwahati','15:55','05:55',130,50,210,550,1450,270,'Daily'),
            ('12815','Purushottam Express','Kolkata','New Delhi','20:15','20:30',140,55,240,850,2150,380,'Daily'),
            ('12726','Hyderabad Bangalore SF','Hyderabad','Bangalore','16:55','06:30',110,55,190,450,1200,220,'Daily'),
            ('17031','Hyderabad Mumbai Express','Hyderabad','Mumbai','14:45','06:35',130,50,220,600,1600,280,'Daily'),
            ('12604','Hyderabad Chennai SF','Hyderabad','Chennai','17:25','05:15',110,50,190,350,950,180,'Daily'),
            ('12957','Jaipur SF Express','Jaipur','Mumbai','16:30','06:55',120,50,200,700,1800,320,'Daily'),
            ('12431','Trivandrum Rajdhani','Trivandrum','New Delhi','11:15','08:25',110,65,0,1050,2750,0,'Tue Fri'),
            ('14715','Guwahati Express','Guwahati','New Delhi','06:30','10:20',140,50,240,900,2350,420,'Daily'),
            ('19301','Ahmedabad Indore Express','Ahmedabad','Indore','22:50','07:05',110,45,200,250,700,130,'Daily'),
            ('11001', 'Deccan Express', 'Mumbai', 'Pune', '07:00', '10:25', 120, 40, 200, 250.00, 850.00, 120.00, 'Daily'),
            ('11002', 'Deccan Express', 'Pune', 'Mumbai', '17:15', '20:40', 120, 40, 200, 250.00, 850.00, 120.00, 'Daily'),
            ('12123', 'Deccan Queen', 'Mumbai', 'Pune', '17:10', '20:25', 0, 60, 180, 0.00, 950.00, 150.00, 'Daily'),
            ('12124', 'Deccan Queen', 'Pune', 'Mumbai', '07:15', '10:25', 0, 60, 180, 0.00, 950.00, 150.00, 'Daily'),
            ('12675', 'Kovai Express', 'Chennai', 'Coimbatore', '14:15', '21:30', 130, 50, 210, 420.00, 1200.00, 180.00, 'Daily'),
            ('12676', 'Kovai Express', 'Coimbatore', 'Chennai', '06:10', '13:20', 130, 50, 210, 420.00, 1200.00, 180.00, 'Daily'),
            ('12677', 'Bangalore Intercity', 'Bangalore', 'Chennai', '06:00', '11:30', 120, 45, 200, 350.00, 950.00, 160.00, 'Daily'),
            ('12678', 'Bangalore Intercity', 'Chennai', 'Bangalore', '17:30', '22:50', 120, 45, 200, 350.00, 950.00, 160.00, 'Daily'),
            ('12791', 'Secunderabad Express', 'Bangalore', 'Hyderabad', '22:15', '08:10', 130, 50, 210, 500.00, 1400.00, 250.00, 'Daily'),
            ('12792', 'Secunderabad Express', 'Hyderabad', 'Bangalore', '20:30', '06:25', 130, 50, 210, 500.00, 1400.00, 250.00, 'Daily'),
            ('12827', 'Howrah Express', 'Chennai', 'Kolkata', '19:00', '04:30', 150, 60, 240, 850.00, 2200.00, 400.00, 'Daily'),
            ('12828', 'Howrah Express', 'Kolkata', 'Chennai', '17:20', '02:40', 150, 60, 240, 850.00, 2200.00, 400.00, 'Daily'),
            ('12967', 'Jaipur Express', 'Mumbai', 'Jaipur', '23:00', '14:15', 140, 55, 220, 700.00, 1800.00, 320.00, 'Daily'),
            ('12968', 'Jaipur Express', 'Jaipur', 'Mumbai', '16:30', '07:40', 140, 55, 220, 700.00, 1800.00, 320.00, 'Daily'),
            ('12201', 'Duronto Express', 'Mumbai', 'Delhi', '23:30', '15:50', 110, 70, 0, 950.00, 2400.00, 0.00, 'Daily'),
            ('12202', 'Duronto Express', 'Delhi', 'Mumbai', '22:10', '14:20', 110, 70, 0, 950.00, 2400.00, 0.00, 'Daily'),
            ('12655', 'Navjeevan Express', 'Ahmedabad', 'Chennai', '21:00', '09:15', 150, 60, 230, 900.00, 2300.00, 420.00, 'Daily'),
            ('12656', 'Navjeevan Express', 'Chennai', 'Ahmedabad', '09:40', '21:30', 150, 60, 230, 900.00, 2300.00, 420.00, 'Daily'),
            ('16381', 'Kanyakumari Express', 'Mumbai', 'Kanyakumari', '15:45', '11:30', 150, 65, 240, 1100.00, 2800.00, 480.00, 'Daily'),
            ('16382', 'Kanyakumari Express', 'Kanyakumari', 'Mumbai', '14:00', '09:20', 150, 65, 240, 1100.00, 2800.00, 480.00, 'Daily'),
        ]

        # Requirement: each directed route (source -> destination) should have exactly 3 trains.
        # Keep the first 3 occurrences from the seed list for every (source_city, destination_city) pair.
        route_cap = 3
        route_counts = {}
        filtered_trains = []
        for t in trains:
            key = (t[2], t[3])  # (src_city, dest_city)
            if route_counts.get(key, 0) < route_cap:
                filtered_trains.append(t)
                route_counts[key] = route_counts.get(key, 0) + 1
        trains = filtered_trains

        import math
        for t in trains:
            # t = (num, name, src, dest, dep, arr, slp_tot, ac_tot, gen_tot, slp_f, ac_f, gen_f, days)
            # Calculate coaches based on total seats to populate our new schema
            slp_coaches = max(0, math.ceil(t[6] / 72))
            ac_coaches = max(0, math.ceil(t[7] / 48))
            gen_coaches = max(0, math.ceil(t[8] / 90))
            
            cur.execute("""INSERT INTO trains (train_number,train_name,source,destination,departure_time,arrival_time,
                           sleeper_coaches,sleeper_seats_per_coach,ac_coaches,ac_seats_per_coach,
                           general_coaches,general_seats_per_coach,sleeper_fare,ac_fare,general_fare,days_of_operation)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,72,%s,48,%s,90,%s,%s,%s,%s) ON CONFLICT DO NOTHING""", 
                        (t[0], t[1], t[2], t[3], t[4], t[5], slp_coaches, ac_coaches, gen_coaches, t[9], t[10], t[11], t[12]))
        conn.commit()
        # Step 4: Install PostgreSQL enhancements (procedures, functions, triggers, views)
        with open('db_enhancements.sql', 'r') as f:
            cur.execute(f.read())
        conn.commit()

        # Step 5: Ensure every city pair has at least 3 trains in each direction
        # (based on stations.city list, matching what the search UI lets you pick).
        cur.execute("SELECT DISTINCT city FROM stations ORDER BY city")
        cities = [row[0] for row in cur.fetchall()]

        def make_train_number():
            # 10 chars total (fits trains.train_number VARCHAR(10))
            # Use random digits to avoid collisions across routes/cities.
            return "RT" + ''.join(random.choices(string.digits, k=8))

        for src in cities:
            for dest in cities:
                if src == dest:
                    continue
                # How many trains currently exist for this route?
                cur.execute(
                    "SELECT COUNT(*) FROM trains WHERE source=%s AND destination=%s",
                    (src, dest),
                )
                current_count = cur.fetchone()[0] or 0
                for i in range(current_count, 3):
                    name = f"{src} - {dest} Express {i + 1}"
                    # Simple generic timings & fares
                    dep_times = ["06:00", "12:00", "18:00"]
                    arr_times = ["12:00", "18:00", "23:55"]
                    dep = dep_times[i % len(dep_times)]
                    arr = arr_times[i % len(arr_times)]
                    sleeper_coaches = 4
                    ac_coaches = 2
                    general_coaches = 3
                    sleeper_fare = 500.0
                    ac_fare = 1200.0
                    general_fare = 250.0
                    # Retry until we successfully insert a unique train_number.
                    inserted = False
                    for _ in range(20):
                        tn = make_train_number()
                        cur.execute(
                            """
                            INSERT INTO trains (
                                train_number, train_name, source, destination,
                                departure_time, arrival_time,
                                sleeper_coaches, sleeper_seats_per_coach,
                                ac_coaches, ac_seats_per_coach,
                                general_coaches, general_seats_per_coach,
                                sleeper_fare, ac_fare, general_fare, days_of_operation
                            )
                            VALUES (
                                %s,%s,%s,%s,
                                %s,%s,
                                %s,72,
                                %s,48,
                                %s,90,
                                %s,%s,%s,'Daily'
                            )
                            ON CONFLICT (train_number) DO NOTHING
                            RETURNING id
                            """,
                            (
                                tn,
                                name,
                                src,
                                dest,
                                dep,
                                arr,
                                sleeper_coaches,
                                ac_coaches,
                                general_coaches,
                                sleeper_fare,
                                ac_fare,
                                general_fare,
                            ),
                        )
                        if cur.fetchone():
                            inserted = True
                            break
                    if not inserted:
                        raise Exception(f"Failed to generate unique train_number for {src}->{dest}")
        conn.commit()
        cur.close()
        conn.close()
        flash('Database initialized with advanced PostgreSQL features! Admin: admin / admin123', 'success')
    except Exception as e:
        flash(f'Setup error: {str(e)}', 'danger')
    return redirect(url_for('home'))

# ── Public Pages ─────────────────────────────────────────────────
@app.route('/')
def home():
    return render_template('index.html')

# ── User Auth ────────────────────────────────────────────────────
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        email = request.form['email'].strip()
        password = request.form['password']
        full_name = request.form['full_name'].strip()
        phone = request.form.get('phone','').strip()
        if not all([username, email, password, full_name]):
            flash('All fields are required.', 'danger')
            return redirect(url_for('register'))
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return redirect(url_for('register'))
        try:
            pw_hash = generate_password_hash(password)
            query_db("INSERT INTO users (username,email,password_hash,full_name,phone) VALUES (%s,%s,%s,%s,%s)",
                     (username, email, pw_hash, full_name, phone), commit=True)
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        except psycopg2.errors.UniqueViolation:
            flash('Username or email already exists.', 'danger')
        except Exception as e:
            flash(f'Error: {str(e)}', 'danger')
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        user = query_db("SELECT * FROM users WHERE username=%s", (username,), one=True)
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['full_name'] = user['full_name']
            flash(f'Welcome back, {user["full_name"]}!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('home'))

# ── User Dashboard ───────────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    stats = {}
    stats['total'] = query_db("SELECT COUNT(*) as c FROM bookings WHERE user_id=%s",(session['user_id'],),one=True)['c']
    stats['confirmed'] = query_db("SELECT COUNT(*) as c FROM bookings WHERE user_id=%s AND status='Confirmed'",(session['user_id'],),one=True)['c']
    stats['cancelled'] = query_db("SELECT COUNT(*) as c FROM bookings WHERE user_id=%s AND status='Cancelled'",(session['user_id'],),one=True)['c']
    recent = query_db("""SELECT b.*, t.train_name, t.train_number, t.source, t.destination
                         FROM bookings b JOIN trains t ON b.train_id=t.id
                         WHERE b.user_id=%s ORDER BY b.booking_date DESC LIMIT 5""", (session['user_id'],))
    return render_template('dashboard.html', stats=stats, recent=recent)

@app.route('/profile')
@login_required
def profile():
    user = query_db("SELECT * FROM users WHERE id=%s",(session['user_id'],),one=True)
    return render_template('profile.html', user=user)

# ── Train Search ─────────────────────────────────────────────────
@app.route('/search')
def search():
    stations = []
    try:
        stations = query_db("SELECT DISTINCT city FROM stations ORDER BY city")
    except Exception:
        # Fallback for legacy schema where stations table may not exist
        stations = query_db("""
            SELECT city FROM (
                SELECT DISTINCT source AS city FROM trains
                UNION
                SELECT DISTINCT destination AS city FROM trains
            ) c
            ORDER BY city
        """)
    return render_template('search.html', stations=stations)

@app.route('/api/search')
def api_search():
    source = request.args.get('source','').strip()
    destination = request.args.get('destination','').strip()
    journey_date = request.args.get('date','')
    if not source or not destination:
        return jsonify({'error':'Source and destination required'}), 400
    # Prefer normalized station search; fallback to legacy columns if schema is older/partial.
    trains = []
    try:
        trains = query_db("""SELECT t.*, s1.station_name as source_name, s2.station_name as destination_name,
                                    s1.city as source_city, s2.city as destination_city
                             FROM trains t
                             JOIN stations s1 ON t.source_id = s1.id
                             JOIN stations s2 ON t.destination_id = s2.id
                             WHERE (LOWER(s1.city) LIKE LOWER(%s) OR LOWER(s1.station_name) LIKE LOWER(%s) OR LOWER(s1.station_code) LIKE LOWER(%s))
                             AND (LOWER(s2.city) LIKE LOWER(%s) OR LOWER(s2.station_name) LIKE LOWER(%s) OR LOWER(s2.station_code) LIKE LOWER(%s))
                             AND t.is_active=TRUE""",
                          (f'%{source}%', f'%{source}%', f'%{source}%', f'%{destination}%', f'%{destination}%', f'%{destination}%'))
    except Exception:
        trains = []

    # If ids aren't populated (NULL), the INNER JOIN returns 0 rows without error.
    # In that case, fallback to legacy `trains.source/trains.destination`.
    if not trains:
        trains = query_db("""SELECT t.*,
                                    t.source AS source_name, t.destination AS destination_name,
                                    t.source AS source_city, t.destination AS destination_city
                             FROM trains t
                             WHERE LOWER(t.source) LIKE LOWER(%s)
                               AND LOWER(t.destination) LIKE LOWER(%s)
                               AND t.is_active=TRUE""",
                          (f'%{source}%', f'%{destination}%'))
    results = []
    for t in trains:
        row = dict(t)
        row['departure_time'] = str(t['departure_time'])
        row['arrival_time'] = str(t['arrival_time'])
        row['sleeper_fare'] = float(t['sleeper_fare'])
        row['ac_fare'] = float(t['ac_fare'])
        row['general_fare'] = float(t['general_fare'])
        if journey_date:
            row['sleeper_avail'] = get_available_seats(t['id'], journey_date, 'Sleeper')
            row['ac_avail'] = get_available_seats(t['id'], journey_date, 'AC')
            row['general_avail'] = get_available_seats(t['id'], journey_date, 'General')
        else:
            row['sleeper_avail'] = t['sleeper_total']
            row['ac_avail'] = t['ac_total']
            row['general_avail'] = t['general_total']
        results.append(row)
    return jsonify(results)

# ── Booking ──────────────────────────────────────────────────────
@app.route('/book/<int:train_id>')
@login_required
def book_page(train_id):
    train = query_db("SELECT * FROM trains WHERE id=%s AND is_active=TRUE",(train_id,),one=True)
    if not train:
        flash('Train not found.', 'danger')
        return redirect(url_for('search'))
    journey_date = request.args.get('date','')
    travel_class = request.args.get('class','Sleeper')
    # Get bogey/seat config
    bogeys = get_bogey_seat_config(travel_class, train)
    booked = get_booked_seats(train_id, journey_date, travel_class) if journey_date else []
    return render_template('book.html', train=train, journey_date=journey_date,
                           travel_class=travel_class, bogeys=bogeys, booked_seats=booked)

@app.route('/api/booked-seats')
@login_required
def api_booked_seats():
    train_id = request.args.get('train_id', type=int)
    journey_date = request.args.get('date', '')
    travel_class = request.args.get('travel_class', 'Sleeper')
    if not train_id or not journey_date:
        return jsonify({'error': 'Missing params'}), 400
    train = query_db("SELECT * FROM trains WHERE id=%s", (train_id,), one=True)
    if not train:
        return jsonify({'error': 'Train not found'}), 404
    bogeys = get_bogey_seat_config(travel_class, train)
    booked = get_booked_seats(train_id, journey_date, travel_class)
    return jsonify({'bogeys': bogeys, 'booked': booked})

@app.route('/book', methods=['POST'])
@login_required
def book_ticket():
    train_id = int(request.form['train_id'])
    journey_date = request.form['journey_date']
    travel_class = request.form['travel_class']
    # Validate date
    try:
        jd = datetime.strptime(journey_date, '%Y-%m-%d').date()
        if jd.year < 2024 or jd.year > 2030 or jd < date.today():
            flash('Please select a valid future journey date.', 'danger')
            return redirect(url_for('book_page', train_id=train_id))
    except ValueError:
        flash('Invalid date format.', 'danger')
        return redirect(url_for('book_page', train_id=train_id))
    names = request.form.getlist('passenger_name[]')
    ages = request.form.getlist('passenger_age[]')
    genders = request.form.getlist('passenger_gender[]')
    bogey_numbers = request.form.getlist('passenger_bogey[]')
    seat_numbers = request.form.getlist('passenger_seat[]')
    if not names or not names[0]:
        flash('At least one passenger is required.', 'danger')
        return redirect(url_for('book_page', train_id=train_id))
    num_passengers = len(names)
    avail = get_available_seats(train_id, journey_date, travel_class)
    if avail < num_passengers:
        flash(f'Only {avail} seats available in {travel_class} class.', 'danger')
        return redirect(url_for('book_page', train_id=train_id))
    # Validate seat selections
    for i in range(num_passengers):
        if i >= len(bogey_numbers) or i >= len(seat_numbers) or not bogey_numbers[i] or not seat_numbers[i]:
            flash('Please select bogey and seat number for all passengers.', 'danger')
            return redirect(url_for('book_page', train_id=train_id, date=journey_date, **{'class': travel_class}))
    # Check for duplicate seat selections within this booking
    seat_combos = [(bogey_numbers[i], seat_numbers[i]) for i in range(num_passengers)]
    if len(set(seat_combos)) != len(seat_combos):
        flash('Each passenger must have a unique seat. Duplicate seats selected.', 'danger')
        return redirect(url_for('book_page', train_id=train_id, date=journey_date, **{'class': travel_class}))
    # Check seats are not already booked
    already_booked = get_booked_seats(train_id, journey_date, travel_class)
    booked_set = {(b['bogey'], b['seat']) for b in already_booked}
    for combo in seat_combos:
        if combo in booked_set:
            flash(f'Seat {combo[1]} in Bogey {combo[0]} is already booked. Please choose another.', 'danger')
            return redirect(url_for('book_page', train_id=train_id, date=journey_date, **{'class': travel_class}))
    # Use PostgreSQL stored procedure for transactional booking
    # sp_book_ticket handles: PNR generation, fare calculation, seat validation,
    # booking + passenger + payment inserts — all in a single DB transaction
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        cur.execute("""SELECT * FROM sp_book_ticket(
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Online'
        )""", (
            session['user_id'], train_id, journey_date, travel_class, num_passengers,
            names, [int(a) for a in ages], genders, bogey_numbers, seat_numbers
        ))
        result = cur.fetchone()
        conn.commit()
        return redirect(url_for('payment_page', booking_id=result['booking_id']))
    except Exception as e:
        conn.rollback()
        flash(f'Booking failed: {str(e)}', 'danger')
        return redirect(url_for('book_page', train_id=train_id))
    finally:
        cur.close()
        conn.close()

@app.route('/payment/<int:booking_id>')
@login_required
def payment_page(booking_id):
    booking = query_db("""SELECT b.*, t.train_name, t.train_number, t.source, t.destination, t.departure_time, t.arrival_time
                          FROM bookings b JOIN trains t ON b.train_id=t.id WHERE b.id=%s AND b.user_id=%s""",
                       (booking_id, session['user_id']), one=True)
    if not booking:
        flash('Booking not found.', 'danger')
        return redirect(url_for('dashboard'))
    payment = query_db("SELECT * FROM payments WHERE booking_id=%s",(booking_id,),one=True)
    return render_template('payment.html', booking=booking, payment=payment)

@app.route('/booking-confirmation/<int:booking_id>')
@login_required
def booking_confirmation(booking_id):
    booking = query_db("""SELECT b.*, t.train_name, t.train_number, t.source, t.destination, t.departure_time, t.arrival_time
                          FROM bookings b JOIN trains t ON b.train_id=t.id WHERE b.id=%s AND b.user_id=%s""",
                       (booking_id, session['user_id']), one=True)
    passengers = query_db("SELECT * FROM passengers WHERE booking_id=%s",(booking_id,))
    payment = query_db("SELECT * FROM payments WHERE booking_id=%s",(booking_id,),one=True)
    refund_info = None
    if booking and str(booking.get('status', '')).strip().lower() == 'cancelled':
        try:
            total_fare_val = float(booking.get('total_fare') or 0)
        except Exception:
            total_fare_val = 0.0

        cancelled_by = str(booking.get('cancelled_by', 'user')).strip().lower()

        # Prefer displaying the rule applied at cancellation time.
        cancellation_dt = None
        try:
            audit = query_db(
                "SELECT created_at FROM booking_audit_log WHERE booking_id=%s AND new_status='Cancelled' ORDER BY created_at DESC LIMIT 1",
                (booking_id,),
                one=True
            )
            cancellation_dt = audit.get('created_at') if audit else None
        except Exception:
            cancellation_dt = None

        # Parse departure datetime as robustly as possible.
        departure_dt = None
        try:
            jd = booking.get('journey_date')
            dt = booking.get('departure_time')
            if jd and dt:
                # dt can be time object or a string depending on driver/schema.
                if isinstance(dt, str):
                    # Accept "HH:MM" or "HH:MM:SS"
                    for fmt in ('%H:%M:%S', '%H:%M'):
                        try:
                            dt_parsed = datetime.strptime(dt, fmt).time()
                            break
                        except Exception:
                            dt_parsed = None
                    if dt_parsed:
                        departure_dt = datetime.combine(jd, dt_parsed)
                else:
                    departure_dt = datetime.combine(jd, dt)
        except Exception:
            departure_dt = None

        # Default computed-by-policy values.
        refund_ratio = 1.0 if cancelled_by == 'admin' else 0.0
        hours_remaining = None

        if cancelled_by == 'admin':
            refund_amount = total_fare_val
            deduction_amount = 0.0
            refund_reason = 'Admin cancellation: full refund (100%)'
        else:
            # Cancellation policy:
            # - < 12 hours remaining => 0% refund
            # - < 24 hours remaining => 50% refund
            # - >= 24 hours remaining => 90% refund
            if departure_dt and cancellation_dt:
                hours_diff = (departure_dt - cancellation_dt).total_seconds() / 3600
                hours_remaining = round(hours_diff, 1)
            elif departure_dt:
                hours_diff = (departure_dt - datetime.now()).total_seconds() / 3600
                hours_remaining = round(hours_diff, 1)
            else:
                hours_diff = None

            if hours_diff is not None:
                if hours_diff < 12:
                    refund_ratio = 0.0
                elif hours_diff < 24:
                    refund_ratio = 0.5
                else:
                    refund_ratio = 0.9

            refund_amount = total_fare_val * refund_ratio
            deduction_amount = total_fare_val - refund_amount
            refund_pct = int(round(refund_ratio * 100))
            hours_part = f' ({hours_remaining} hours remaining at cancellation)' if hours_remaining is not None else ''
            refund_reason = f'User cancellation: {refund_pct}% refund{hours_part}'

        # If DB already recorded the refunded amount, prefer that for display.
        try:
            if payment and str(payment.get('payment_status', '')).strip().lower() == 'refunded' and payment.get('amount') is not None:
                refund_amount_db = float(payment.get('amount'))
                if total_fare_val > 0:
                    refund_ratio = refund_amount_db / total_fare_val
                refund_amount = refund_amount_db
                deduction_amount = total_fare_val - refund_amount_db
        except Exception:
            pass

        refund_info = {
            'refund_amount': refund_amount,
            'deduction_amount': deduction_amount,
            'refund_ratio': refund_ratio,
            'hours_remaining': hours_remaining,
            'refund_reason': refund_reason,
        }

    return render_template(
        'booking_confirm.html',
        booking=booking,
        passengers=passengers,
        payment=payment,
        refund_info=refund_info
    )

@app.route('/download-pdf/<int:booking_id>')
@login_required
def download_pdf(booking_id):
    try:
        booking = query_db(
            """SELECT b.*, t.train_name, t.train_number, t.source, t.destination,
                      t.departure_time, t.arrival_time
               FROM bookings b
               JOIN trains t ON b.train_id=t.id
               WHERE b.id=%s AND b.user_id=%s""",
            (booking_id, session['user_id']),
            one=True
        )
        if not booking:
            return "Booking not found", 404
        if booking.get('status') == 'Cancelled':
            return "Cancelled tickets cannot be downloaded", 403

        passengers = query_db(
            "SELECT name, age, gender, bogey_number, seat_number FROM passengers WHERE booking_id=%s",
            (booking_id,)
        )
        payment = query_db(
            "SELECT transaction_id, payment_status FROM payments WHERE booking_id=%s",
            (booking_id,),
            one=True
        )
    except Exception as e:
        return f"PDF generation failed to fetch booking data: {e}", 500

    # Import lazily so app can still start without the dependency installed.
    try:
        from fpdf import FPDF  # fpdf2
    except Exception:
        return "PDF generator not available on server", 500

    def format_journey(d):
        try:
            return d.strftime('%d %B %Y')
        except Exception:
            return str(d)

    pdf = FPDF(format='A4')
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font('Helvetica', 'B', 16)
    pdf.cell(0, 10, 'Railway Ticket', ln=1, align='C')
    pdf.ln(2)

    pdf.set_font('Helvetica', '', 11)
    pdf.cell(0, 7, f"PNR: {booking.get('pnr', '')}", ln=1)
    pdf.cell(0, 7, f"Train: {booking.get('train_name', '')} (#{booking.get('train_number', '')})", ln=1)
    pdf.cell(0, 7, f"Route: {booking.get('source', '')} -> {booking.get('destination', '')}", ln=1)
    pdf.cell(0, 7, f"Departure: {booking.get('departure_time', '')} | Arrival: {booking.get('arrival_time', '')}", ln=1)
    pdf.cell(0, 7, f"Journey Date: {format_journey(booking.get('journey_date'))}", ln=1)
    pdf.cell(0, 7, f"Class: {booking.get('class', '')}", ln=1)
    total_fare = booking.get('total_fare', 0)
    try:
        total_fare = float(total_fare)
        total_fare_str = f"INR {total_fare:.2f}"
    except Exception:
        total_fare_str = f"INR {total_fare}"
    pdf.cell(0, 7, f"Total Fare: {total_fare_str}", ln=1)
    pdf.cell(0, 7, f"Passengers: {booking.get('num_passengers', len(passengers) or 0)}", ln=1)
    if payment:
        pdf.cell(0, 7, f"Payment Status: {payment.get('payment_status', '')}", ln=1)
        pdf.cell(0, 7, f"Transaction ID: {payment.get('transaction_id', '')}", ln=1)
    pdf.ln(3)

    pdf.set_font('Helvetica', 'B', 12)
    pdf.cell(0, 8, 'Passenger Details', ln=1)
    pdf.ln(1)

    pdf.set_font('Helvetica', '', 11)
    for i, p in enumerate(passengers, start=1):
        pdf.cell(0, 7, f"{i}. {p.get('name', '')} ({p.get('gender', '')})", ln=1)
        pdf.cell(0, 6, f"   Age: {p.get('age', '')} | Bogey: {p.get('bogey_number', '')} | Seat: {p.get('seat_number', '')}", ln=1)
        pdf.ln(1)

    pdf_bytes = pdf.output(dest='S')
    if isinstance(pdf_bytes, str):
        pdf_bytes = pdf_bytes.encode('latin-1', errors='ignore')
    return send_file(
        BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"ticket_{booking.get('pnr', 'booking')}.pdf"
    )

# ── My Bookings ──────────────────────────────────────────────────
@app.route('/my-bookings')
@login_required
def my_bookings():
    bookings = query_db("""SELECT b.*, t.train_name, t.train_number, t.source, t.destination, t.departure_time, t.arrival_time
                           FROM bookings b JOIN trains t ON b.train_id=t.id
                           WHERE b.user_id=%s ORDER BY b.booking_date DESC""", (session['user_id'],))
    return render_template('my_bookings.html', bookings=bookings)

# ── Cancel Booking (uses stored procedure) ───────────────────────
@app.route('/api/calculate-refund/<int:booking_id>')
@login_required
def calculate_refund(booking_id):
    booking = query_db("""SELECT b.total_fare, (b.journey_date + t.departure_time) AS departure_timestamp,
                                 t.train_name, t.train_number
                          FROM bookings b JOIN trains t ON b.train_id = t.id
                          WHERE b.id=%s AND b.user_id=%s AND b.status='Confirmed'""",
                       (booking_id, session['user_id']), one=True)
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
        
    passengers = query_db("SELECT name, bogey_number, seat_number FROM passengers WHERE booking_id=%s", (booking_id,))
    
    departure = booking['departure_timestamp']
    total_fare = float(booking['total_fare'])
    from datetime import datetime
    now = datetime.now()
    diff = departure - now
    hours_diff = diff.total_seconds() / 3600

    if hours_diff < 12:
        refund = 0
    elif hours_diff < 24:
        refund = total_fare * 0.50
    else:
        refund = total_fare * 0.90

    deduction = total_fare - refund
    return jsonify({
        'total_fare': total_fare,
        'refund_amount': refund,
        'deduction': deduction,
        'hours_remaining': round(hours_diff, 1),
        'train_name': booking['train_name'],
        'train_number': booking['train_number'],
        'passengers': passengers
    })

@app.route('/cancel/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    # Verify this booking belongs to current user
    booking = query_db("SELECT * FROM bookings WHERE id=%s AND user_id=%s AND status='Confirmed'",
                       (booking_id, session['user_id']), one=True)
    if not booking:
        flash('Booking not found or already cancelled.', 'danger')
        return redirect(url_for('my_bookings'))
    # Use stored procedure for transactional cancellation
    result = query_db("SELECT * FROM sp_cancel_ticket(%s, 'user')", (booking_id,), one=True, commit=True)
    if result and result['success']:
        flash('Your ticket has been successfully cancelled. ' + result['message'], 'success')
    else:
        flash('Cancellation failed.', 'danger')
    return redirect(url_for('my_bookings'))

# ── Admin ────────────────────────────────────────────────────────
@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        admin = query_db("SELECT * FROM admins WHERE username=%s",(username,),one=True)
        if admin and check_password_hash(admin['password_hash'], password):
            # Clear any user session to avoid conflicts
            session.clear()
            session['admin_id'] = admin['id']
            session['admin_name'] = admin['full_name']
            flash('Welcome, Admin!', 'success')
            return redirect(url_for('admin_dashboard'))
        flash('Invalid admin credentials.', 'danger')
    return render_template('admin/login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_id', None)
    session.pop('admin_name', None)
    flash('Admin logged out.', 'info')
    return redirect(url_for('home'))

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    stats = {
        'trains': query_db("SELECT COUNT(*) as c FROM trains",one=True)['c'],
        'users': query_db("SELECT COUNT(*) as c FROM users",one=True)['c'],
        'bookings': query_db("SELECT COUNT(*) as c FROM bookings",one=True)['c'],
        'revenue': query_db("SELECT COALESCE(SUM(amount),0) as c FROM payments WHERE payment_status='Success'",one=True)['c'],
    }
    recent = query_db("""SELECT b.*, t.train_name, t.train_number, u.full_name as user_name
                         FROM bookings b JOIN trains t ON b.train_id=t.id JOIN users u ON b.user_id=u.id
                         ORDER BY b.booking_date DESC LIMIT 10""")
    return render_template('admin/dashboard.html', stats=stats, recent=recent)

@app.route('/admin/trains')
@admin_required
def admin_trains():
    # Use LEFT JOIN so trains still show even if `source_id/destination_id` aren't populated yet.
    trains = query_db(
        """
        SELECT
            t.*,
            COALESCE(s1.station_name, t.source) AS source_name,
            COALESCE(s2.station_name, t.destination) AS destination_name
        FROM trains t
        LEFT JOIN stations s1 ON t.source_id = s1.id
        LEFT JOIN stations s2 ON t.destination_id = s2.id
        ORDER BY t.train_number
        """
    )
    stations = query_db("SELECT id, station_name, city FROM stations ORDER BY city, station_name")
    return render_template('admin/trains.html', trains=trains, stations=stations)

@app.route('/admin/trains/add', methods=['POST'])
@admin_required
def admin_add_train():
    try:
        query_db("SELECT * FROM sp_admin_add_train(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                 (request.form['train_number'], request.form['train_name'], int(request.form['source_id']),
                  int(request.form['destination_id']), request.form['departure_time'], request.form['arrival_time'],
                  int(request.form.get('ac_coaches',2)), int(request.form.get('ac_seats_per_coach',48)),
                  int(request.form.get('sleeper_coaches',5)), int(request.form.get('sleeper_seats_per_coach',72)),
                  int(request.form.get('general_coaches',3)), int(request.form.get('general_seats_per_coach',90)),
                  float(request.form.get('sleeper_fare',0)), float(request.form.get('ac_fare',0)), 
                  float(request.form.get('general_fare',0)), request.form.get('days_of_operation','Daily')),
                 one=True,
                 commit=True)
        flash('Train added successfully!', 'success')
    except psycopg2.errors.UniqueViolation:
        flash('Train number already exists.', 'danger')
    except Exception as e:
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('admin_trains'))

@app.route('/admin/trains/update/<int:train_id>', methods=['POST'])
@admin_required
def admin_update_train(train_id):
    try:
        sid = int(request.form['source_id'])
        did = int(request.form['destination_id'])
        # Get station codes for the strings
        s1 = query_db("SELECT station_code FROM stations WHERE id=%s", (sid,), one=True)
        s2 = query_db("SELECT station_code FROM stations WHERE id=%s", (did,), one=True)

        query_db("""UPDATE trains SET train_name=%s,source=%s,destination=%s,source_id=%s,destination_id=%s,
                    departure_time=%s,arrival_time=%s,
                    ac_coaches=%s,ac_seats_per_coach=%s,sleeper_coaches=%s,sleeper_seats_per_coach=%s,
                    general_coaches=%s,general_seats_per_coach=%s,sleeper_fare=%s,ac_fare=%s,general_fare=%s,
                    days_of_operation=%s,is_active=%s WHERE id=%s""",
                 (request.form['train_name'], s1['station_code'], s2['station_code'], sid, did,
                  request.form['departure_time'], request.form['arrival_time'],
                  int(request.form.get('ac_coaches',2)), int(request.form.get('ac_seats_per_coach',48)),
                  int(request.form.get('sleeper_coaches',5)), int(request.form.get('sleeper_seats_per_coach',72)),
                  int(request.form.get('general_coaches',3)), int(request.form.get('general_seats_per_coach',90)),
                  float(request.form.get('sleeper_fare',0)), float(request.form.get('ac_fare',0)), 
                  float(request.form.get('general_fare',0)), request.form.get('days_of_operation','Daily'),
                  'is_active' in request.form, train_id), commit=True)
        flash('Train updated successfully!', 'success')
    except Exception as e:
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('admin_trains'))

@app.route('/admin/trains/delete/<int:train_id>', methods=['POST'])
@admin_required
def admin_delete_train(train_id):
    action = request.form.get('action', 'delete')
    try:
        if action == 'soft':
            query_db("UPDATE trains SET is_active=FALSE WHERE id=%s", (train_id,), commit=True)
            flash('Train marked as inactive.', 'success')
        else:
            # Check for bookings
            bookings_res = query_db("SELECT COUNT(*) as active_count FROM bookings WHERE train_id=%s AND status='Confirmed'", (train_id,), one=True)
            active_count = bookings_res['active_count'] if bookings_res else 0
            
            if active_count > 0:
                flash(f'Cannot delete train with {active_count} active bookings. Mark as inactive instead.', 'danger')
            else:
                query_db("DELETE FROM trains WHERE id=%s",(train_id,), commit=True)
                flash('Train deleted successfully.', 'success')
    except Exception as e:
        flash(f'Error: {str(e)}', 'danger')
    return redirect(url_for('admin_trains'))

@app.route('/api/admin/train-info/<int:train_id>')
@admin_required
def admin_train_info(train_id):
    # Same LEFT JOIN + fallback to avoid empty results if station ids are missing.
    train = query_db(
        """
        SELECT
            t.*,
            COALESCE(s1.station_name, t.source) AS source_name,
            COALESCE(s2.station_name, t.destination) AS destination_name,
            (SELECT count(*) FROM bookings WHERE train_id=t.id AND status='Confirmed') as active_bookings
        FROM trains t
        LEFT JOIN stations s1 ON t.source_id = s1.id
        LEFT JOIN stations s2 ON t.destination_id = s2.id
        WHERE t.id=%s
        """,
        (train_id,),
        one=True
    )
    if not train or not train['id']:
        return jsonify({'error': 'Train not found or station links broken'}), 404
    
    # Format time for JSON
    res = dict(train)
    res['departure_time'] = str(train['departure_time'])
    res['arrival_time'] = str(train['arrival_time'])
    res['sleeper_fare'] = float(train['sleeper_fare'])
    res['ac_fare'] = float(train['ac_fare'])
    res['general_fare'] = float(train['general_fare'])
    return jsonify(res)

@app.route('/admin/bookings')
@admin_required
def admin_bookings():
    bookings = query_db("""SELECT b.*, t.train_name, t.train_number, t.source, t.destination,
                           u.full_name as user_name, u.email
                           FROM bookings b JOIN trains t ON b.train_id=t.id JOIN users u ON b.user_id=u.id
                           ORDER BY b.booking_date DESC""")
    return render_template('admin/bookings.html', bookings=bookings)

@app.route('/api/admin/calculate-refund/<int:booking_id>')
@admin_required
def admin_calculate_refund(booking_id):
    booking = query_db("""SELECT b.total_fare, (b.journey_date + t.departure_time) AS departure_timestamp,
                                 t.train_name, t.train_number, b.class, b.status, p.payment_status, u.full_name
                          FROM bookings b 
                          JOIN trains t ON b.train_id = t.id
                          JOIN users u ON b.user_id = u.id
                          LEFT JOIN payments p ON b.id = p.booking_id
                          WHERE b.id=%s""", (booking_id,), one=True)
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
        
    passengers = query_db("SELECT name, bogey_number, seat_number FROM passengers WHERE booking_id=%s", (booking_id,))
    
    # For admin, the refund is always 100% and deduction is 0
    total_fare = float(booking['total_fare'])
    refund = total_fare
    deduction = 0

    return jsonify({
        'total_fare': total_fare,
        'refund_amount': refund,
        'deduction': deduction,
        'train_name': booking['train_name'],
        'train_number': booking['train_number'],
        'user_name': booking['full_name'],
        'class': booking['class'],
        'payment_status': booking['payment_status'],
        'status': booking['status'],
        'passengers': passengers
    })

@app.route('/admin/cancel/<int:booking_id>', methods=['POST'])
@admin_required
def admin_cancel_booking(booking_id):
    booking = query_db("SELECT * FROM bookings WHERE id=%s AND status='Confirmed'",
                       (booking_id,), one=True)
    if not booking:
        flash('Booking not found or already cancelled.', 'danger')
        return redirect(url_for('admin_bookings'))
    # Use stored procedure for transactional cancellation with audit logging
    result = query_db("SELECT * FROM sp_cancel_ticket(%s, 'admin')", (booking_id,), one=True, commit=True)
    if result and result['success']:
        flash('Booking cancelled successfully. Full refund processed for user.', 'success')
    else:
        flash('Cancellation failed.', 'danger')
    return redirect(url_for('admin_bookings'))

# ── Admin Reports (powered by PostgreSQL views & functions) ──────
@app.route('/admin/reports')
@admin_required
def admin_reports():
    report_type = request.args.get('type', 'most_booked')
    data = []
    summary = {}

    if report_type == 'most_booked':
        data = query_db("SELECT * FROM fn_report_most_booked_trains(10)")
        summary = query_db("""SELECT COUNT(*) as total_trains,
            COALESCE(SUM(total_bookings),0) as total_bookings,
            COALESCE(SUM(total_revenue),0) as total_revenue
            FROM fn_report_most_booked_trains(100)""", one=True)

    elif report_type == 'daily':
        target_date = request.args.get('date', date.today().isoformat())
        data = query_db("SELECT * FROM fn_report_daily_bookings(%s)", (target_date,))
        summary = query_db("""SELECT * FROM vw_daily_booking_report WHERE report_date = %s""",
                          (target_date,), one=True)
        if not summary:
            summary = {'total_bookings': 0, 'confirmed': 0, 'cancelled': 0, 'daily_revenue': 0, 'daily_passengers': 0}

    elif report_type == 'revenue':
        target_year = int(request.args.get('year', date.today().year))
        target_month = int(request.args.get('month', date.today().month))
        data = query_db("SELECT * FROM fn_report_monthly_revenue(%s, %s)", (target_year, target_month))
        summary = query_db("""SELECT * FROM vw_monthly_revenue_report
            WHERE booking_year = %s AND booking_month = %s""",
            (target_year, target_month), one=True)
        if not summary:
            summary = {'total_bookings': 0, 'confirmed_bookings': 0, 'cancelled_bookings': 0,
                      'total_revenue': 0, 'avg_fare': 0, 'total_passengers': 0}

    elif report_type == 'cancellations':
        start = request.args.get('start', (date.today() - __import__('datetime').timedelta(days=30)).isoformat())
        end = request.args.get('end', date.today().isoformat())
        data = query_db("SELECT * FROM fn_report_cancellations(%s, %s)", (start, end))
        summary_q = query_db("""SELECT COUNT(*) as total_cancelled,
            COALESCE(SUM(total_fare),0) as refund_total
            FROM bookings WHERE status='Cancelled'
            AND booking_date::DATE BETWEEN %s AND %s""", (start, end), one=True)
        summary = summary_q if summary_q else {'total_cancelled': 0, 'refund_total': 0}

    elif report_type == 'passenger_count':
        data = query_db("SELECT * FROM fn_report_passenger_count_per_train()")
        summary = query_db("""SELECT
            COALESCE(SUM(total_passengers),0) as grand_total_passengers,
            COUNT(*) as total_trains
            FROM fn_report_passenger_count_per_train()""", one=True)

    # Also fetch audit log for display
    audit_log = query_db("""SELECT * FROM booking_audit_log ORDER BY created_at DESC LIMIT 20""")

    return render_template('admin/reports.html', report_type=report_type, data=data,
                          summary=summary, audit_log=audit_log)

# ── Run ──────────────────────────────────────────────────────────
def get_available_port(start_port=5000, max_tries=20):
    """Return the first free localhost port from start_port upwards."""
    for port in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if sock.connect_ex(('127.0.0.1', port)) != 0:
                return port
    return start_port

if __name__ == '__main__':
    port = get_available_port(5000)
    if port != 5000:
        print(f"Port 5000 is busy, starting on port {port} instead.")
    app.run(debug=True, port=port)
