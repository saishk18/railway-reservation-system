// ── Navbar Scroll & Toggle ───────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    const nav = document.getElementById('main-nav');
    const toggle = document.getElementById('nav-toggle');
    const links = document.getElementById('nav-links');

    window.addEventListener('scroll', () => {
        nav?.classList.toggle('scrolled', window.scrollY > 50);
    });

    toggle?.addEventListener('click', () => {
        links?.classList.toggle('active');
    });

    // Close mobile nav on link click
    links?.querySelectorAll('a').forEach(a => {
        a.addEventListener('click', () => links.classList.remove('active'));
    });

    // Auto-dismiss flash messages
    document.querySelectorAll('.flash').forEach(f => {
        setTimeout(() => { f.style.opacity = '0'; f.style.transform = 'translateX(100%)'; setTimeout(() => f.remove(), 400); }, 5000);
    });
});

// ── Search Trains ────────────────────────────────────
function searchTrains(e) {
    e.preventDefault();
    const source = document.getElementById('source').value.trim();
    const dest = document.getElementById('destination').value.trim();
    const date = document.getElementById('journey_date').value;
    if (!source || !dest) { alert('Please enter source and destination'); return; }

    const results = document.getElementById('search-results');
    results.innerHTML = '<div style="text-align:center;padding:2rem;color:var(--text-muted)"><i class="fas fa-spinner fa-spin fa-2x"></i><p>Searching trains...</p></div>';

    fetch(`/api/search?source=${encodeURIComponent(source)}&destination=${encodeURIComponent(dest)}&date=${date}`)
        .then(r => r.json())
        .then(trains => {
            if (trains.error) { results.innerHTML = `<div class="card" style="text-align:center;padding:2rem"><i class="fas fa-exclamation-circle" style="color:var(--red);font-size:2rem"></i><p>${trains.error}</p></div>`; return; }
            if (!trains.length) { results.innerHTML = '<div class="card" style="text-align:center;padding:2rem"><i class="fas fa-train" style="color:var(--text-muted);font-size:2rem"></i><p style="margin-top:1rem;color:var(--text-muted)">No trains found for this route.</p></div>'; return; }
            results.innerHTML = `<h3 style="margin-bottom:1rem;display:flex;align-items:center;gap:8px"><i class="fas fa-list" style="color:var(--accent)"></i>${trains.length} Train(s) Found</h3>` + trains.map(t => renderTrainCard(t, date)).join('');
        })
        .catch(() => { results.innerHTML = '<div class="card" style="text-align:center;padding:2rem;color:var(--red)">Error searching. Please try again.</div>'; });
}

function renderTrainCard(t, date) {
    const sleeper = t.sleeper_total > 0 ? `<div class="fare-badge" onclick="selectClass(this,'Sleeper')"><div class="class-name">Sleeper</div><div class="fare-amount">₹${t.sleeper_fare}</div><div class="seats ${t.sleeper_avail < 10 ? 'low' : ''}">${t.sleeper_avail} seats</div></div>` : '';
    const ac = t.ac_total > 0 ? `<div class="fare-badge" onclick="selectClass(this,'AC')"><div class="class-name">AC</div><div class="fare-amount">₹${t.ac_fare}</div><div class="seats ${t.ac_avail < 10 ? 'low' : ''}">${t.ac_avail} seats</div></div>` : '';
    const general = t.general_total > 0 ? `<div class="fare-badge" onclick="selectClass(this,'General')"><div class="class-name">General</div><div class="fare-amount">₹${t.general_fare}</div><div class="seats ${t.general_avail < 10 ? 'low' : ''}">${t.general_avail} seats</div></div>` : '';

    return `<div class="card train-card">
        <div class="train-header"><div><div class="train-name">${t.train_name}</div><div class="train-number">#${t.train_number} • ${t.days_of_operation}</div></div></div>
        <div class="train-route"><div class="train-station"><div class="time">${t.departure_time}</div><div class="city">${t.source_city} - ${t.source_name}</div></div><div class="train-line"></div><div class="train-station"><div class="time">${t.arrival_time}</div><div class="city">${t.destination_city} - ${t.destination_name}</div></div></div>
        <div class="train-fares">${sleeper}${ac}${general}</div>
        <div class="train-actions"><a href="/book/${t.id}?date=${date}&class=Sleeper" class="btn btn-primary btn-sm" id="book-btn-${t.id}"><i class="fas fa-ticket-alt"></i> Book Now</a></div>
    </div>`;
}

function selectClass(el, cls) {
    const card = el.closest('.train-card');
    card.querySelectorAll('.fare-badge').forEach(b => b.classList.remove('selected'));
    el.classList.add('selected');
    const bookBtn = card.querySelector('.train-actions a');
    if (bookBtn) {
        const url = new URL(bookBtn.href);
        url.searchParams.set('class', cls);
        bookBtn.href = url.toString();
    }
}

// ── Passenger Management ─────────────────────────────
let passengerCount = 1;
function addPassenger() {
    if (passengerCount >= 6) { alert('Maximum 6 passengers per booking'); return; }
    passengerCount++;
    const container = document.getElementById('passengers-container');
    const div = document.createElement('div');
    div.className = 'passenger-block';
    div.innerHTML = `<button type="button" class="remove-passenger" onclick="removePassenger(this)"><i class="fas fa-times"></i></button>
        <h4><i class="fas fa-user"></i> Passenger ${passengerCount}</h4>
        <div class="form-row"><div class="form-group"><label>Full Name</label><input type="text" name="passenger_name[]" class="form-control" required placeholder="Enter name"></div>
        <div class="form-group"><label>Age</label><input type="number" name="passenger_age[]" class="form-control" required min="1" max="120" placeholder="Age"></div></div>
        <div class="form-group"><label>Gender</label><select name="passenger_gender[]" class="form-control" required><option value="Male">Male</option><option value="Female">Female</option><option value="Other">Other</option></select></div>`;
    container.appendChild(div);
    updateFare();
}

function removePassenger(btn) {
    btn.closest('.passenger-block').remove();
    passengerCount--;
    document.querySelectorAll('.passenger-block h4').forEach((h, i) => { h.innerHTML = `<i class="fas fa-user"></i> Passenger ${i + 1}`; });
    updateFare();
}

function updateFare() {
    const fareEl = document.getElementById('per-fare');
    const totalEl = document.getElementById('total-fare');
    if (fareEl && totalEl) {
        const perFare = parseFloat(fareEl.dataset.fare || 0);
        const count = document.querySelectorAll('.passenger-block').length;
        totalEl.textContent = `₹${(perFare * count).toFixed(2)}`;
    }
}

// ── Modal ────────────────────────────────────────────
function openModal(id) {
    document.getElementById(id)?.classList.add('active');
}
function closeModal(id) {
    document.getElementById(id)?.classList.remove('active');
}

// ── Admin: Delete Train ──────────────────────────────
function confirmDelete(id) {
    const modal = document.getElementById('delete-modal');
    const content = document.getElementById('delete-modal-content');
    const form = document.getElementById('delete-form');
    const actionInput = document.getElementById('delete-action');
    const submitBtn = document.getElementById('confirm-delete-btn');

    openModal('delete-modal');
    content.innerHTML = '<div style="text-align:center;padding:2rem"><i class="fas fa-spinner fa-spin fa-2x"></i><p>Fetching train details...</p></div>';
    
    fetch(`/api/admin/train-info/${id}`)
        .then(r => r.json())
        .then(t => {
            if (t.error) {
                content.innerHTML = `<p style="color:var(--red)">${t.error}</p>`;
                return;
            }
            
            form.action = `/admin/trains/delete/${id}`;
            const totalSeats = t.ac_total + t.sleeper_total + t.general_total;
            
            let warning = '';
            if (t.active_bookings > 0) {
                warning = `<div class="flash flash-danger" style="margin-bottom:1rem;position:static;transform:none;opacity:1">
                    <i class="fas fa-exclamation-triangle"></i>
                    <span>This train has <strong>${t.active_bookings} active booking(s)</strong> and cannot be permanently deleted.</span>
                </div>`;
                submitBtn.textContent = 'Mark Inactive (Soft Delete)';
                submitBtn.className = 'btn btn-orange';
                actionInput.value = 'soft';
            } else {
                submitBtn.textContent = 'Confirm Permanent Delete';
                submitBtn.className = 'btn btn-danger';
                actionInput.value = 'delete';
            }

            content.innerHTML = `
                ${warning}
                <div style="background:var(--bg-light);padding:1rem;border-radius:8px;font-size:0.9rem">
                    <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem"><strong>Train:</strong> <span>#${t.train_number} - ${t.train_name}</span></div>
                    <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem"><strong>Route:</strong> <span>${t.source_name} → ${t.destination_name}</span></div>
                    <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem"><strong>Time:</strong> <span>${t.departure_time} - ${t.arrival_time}</span></div>
                    <div style="display:flex;justify-content:space-between;margin-bottom:0.5rem"><strong>Total Capacity:</strong> <span>${totalSeats} seats</span></div>
                    <div style="display:flex;justify-content:space-between"><strong>Active Bookings:</strong> <span style="color:${t.active_bookings > 0 ? 'var(--red)' : 'var(--green)'};font-weight:700">${t.active_bookings}</span></div>
                </div>
                <p style="margin-top:1rem;font-weight:500;text-align:center">Are you sure you want to proceed with this action?</p>
            `;
        })
        .catch(err => {
            content.innerHTML = `<p style="color:var(--red)">Error fetching train data. Please try again.</p>`;
        });
}

function deleteTrain(id) {
    confirmDelete(id);
}

// ── Date Validation ──────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    const dateInputs = document.querySelectorAll('input[type="date"]');
    const today = new Date().toISOString().split('T')[0];
    dateInputs.forEach(d => { if (!d.min) d.min = today; });
});
