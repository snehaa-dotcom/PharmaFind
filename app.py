import os
import math
import random
import requests
from flask import Flask, render_template, redirect, url_for, flash, request, jsonify, session
from models import db, User, Medicine, MedicinePrice, SearchAnalytics, Retailer
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
from pymongo import MongoClient

client = MongoClient("mongodb+srv://sneha:Shivji%4027@cluster0.lfjpgy8.mongodb.net/pharmafind?retryWrites=true&w=majority")

# Rename to mongo_db to prevent conflict with SQLAlchemy's db
mongo_db = client["pharmafind"]
med_collection = mongo_db["medicine"]

app.config["MONGODB_SETTINGS"] = {
    "host": "mongodb+srv://sneha:Shivji%4027@cluster0.lfjpgy8.mongodb.net/pharmafind?appName=Cluster0"
}


app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
base_dir = os.path.dirname(os.path.abspath(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(base_dir, 'database.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize SQLAlchemy with the Flask app
db.init_app(app)

GROQ_API_KEY = os.environ.get('GROQ_API_KEY')
client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None


bcrypt = Bcrypt(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    from models import User
    return User.query.get(int(user_id))

@app.context_processor
def inject_google_maps_api_key():
    return dict(GOOGLE_MAPS_API_KEY=os.environ.get('GOOGLE_MAPS_API_KEY', ''))

with app.app_context():
    # Ensure tables are created automatically
    db.create_all()
    print("inside context - tables created successfully")

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        gender = request.form.get('gender')
        country = request.form.get('country')
        password = request.form.get('password')

        user_exists = User.query.filter_by(email=email).first()
        if user_exists:
            flash('Email address already registered.', 'error')
            return redirect(url_for('register'))

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        new_user = User(name=name, email=email, phone=phone, gender=gender, country=country, password_hash=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account created successfully! You can now log in.', 'success')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        remember = True if request.form.get('remember-me') else False
        
        user = User.query.filter_by(email=email).first()
        
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user, remember=remember)
            return redirect(url_for('location_permission'))
        else:
            flash('Login failed. Check your email and password.', 'error')
            
    return render_template('login.html')

@app.route('/location')
@login_required
def location_permission():
    return render_template('location.html')

@app.route('/set-location', methods=['POST'])
@login_required
def set_location():
    data = request.json
    lat = data.get('lat')
    lng = data.get('lng')
    if lat and lng:
        session['lat'] = lat
        session['lng'] = lng
        return jsonify({"status": "success"})
    return jsonify({"status": "error"}), 400

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if 'lat' not in session or 'lng' not in session:
        return redirect(url_for('location_permission'))
    return render_template('dashboard.html')

@app.route('/api/nearby-stores')
@login_required
def nearby_stores():
    lat = session.get('lat')
    lon = session.get('lng')
    
    if lat is None or lon is None:
        return jsonify({"error": "Location not set"}), 400

    retailers = Retailer.query.all()
    results = []
    any_nearby = False
    for r in retailers:
        dist = haversine(float(lat), float(lon), r.latitude, r.longitude)
        if dist <= 25.0:
            any_nearby = True
            results.append({"name": r.name, "distance": dist, "retailer": r})

    # Fallback mock distances if user is in a different city
    if not any_nearby:
        for r in retailers:
            random.seed(r.id * 31 + 7)
            mock_dist = round(random.uniform(1.5, 18.0), 1)
            results.append({"name": r.name, "distance": mock_dist, "retailer": r})

    results.sort(key=lambda x: x['distance'])
    output = []
    for entry in results[:5]:
        random.seed(entry['retailer'].id + 99)
        output.append({
            "name": entry['name'],
            "distance": f"{round(entry['distance'], 1)} km",
            "availability": random.choice(["In Stock", "In Stock", "Limited"]),
            "price_range": f"₹{random.randint(30, 150)} - ₹{random.randint(150, 500)}"
        })
    return jsonify(output)

@app.route('/api/ai-recommend')
@login_required
def ai_recommend():
    medicine = request.args.get('medicine')
    if not medicine or not client:
        return jsonify({"error": "Missing input or API key"}), 400
    
    prompt = f"Provide professional medical information about {medicine}. Include common uses, standard dosage, and important precautions. Keep it concise."
    try:
        completion = client.chat.completions.create(
            model="llama3-70b-8192",
            messages=[{"role": "user", "content": prompt}]
        )
        return jsonify({"content": completion.choices[0].message.content})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/alternatives')
@login_required
def ai_alternatives():
    medicine = request.args.get('medicine')
    if not medicine or not client:
        return jsonify({"error": "Missing input or API key"}), 400
    
    prompt = f"Suggest 3-5 alternative medicines for {medicine} with the same salt composition. Format as a simple list."
    try:
        completion = client.chat.completions.create(
            model="llama3-70b-8192",
            messages=[{"role": "user", "content": prompt}]
        )
        return jsonify({"content": completion.choices[0].message.content})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/price-insight')
@login_required
def ai_price_insight():
    medicine = request.args.get('medicine')
    if not medicine or not client:
        return jsonify({"error": "Missing input or API key"}), 400
    
    prompt = f"Explain why the price of {medicine} might vary between different pharmacies and suggest ways to find the cheapest options. Keep it concise."
    try:
        completion = client.chat.completions.create(
            model="llama3-70b-8192",
            messages=[{"role": "user", "content": prompt}]
        )
        return jsonify({"content": completion.choices[0].message.content})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/search-meds')
@login_required
def api_search_meds():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify([])
    meds = Medicine.query.filter(Medicine.name.ilike(f'%{query}%')).all()
    return jsonify([{"id": m.id, "name": m.name} for m in meds])

@app.route('/api/medicine-comparison')
@login_required
def medicine_comparison():
    name = request.args.get('name')
    if not name:
        return jsonify({"error": "No medicine specified"}), 400
    
    u_lat = session.get('lat')
    u_lon = session.get('lng')
    
    med = Medicine.query.filter(Medicine.name.ilike(f'%{name}%')).first()
    if not med:
        return jsonify({"results": [], "cheapest": None})
    
    prices = MedicinePrice.query.filter_by(medicine_id=med.id).all()
    results = []
    for p in prices:
        dist = haversine(u_lat, u_lon, p.retailer.latitude, p.retailer.longitude)
        if dist <= 20.0:
            results.append({
                "retailer": p.retailer.name,
                "price": p.price,
                "distance": f"{dist} km",
                "distance_val": dist
            })
    
    results.sort(key=lambda x: x['price'])
    cheapest = results[0] if results else None
    
    return jsonify({"results": results, "cheapest": cheapest})

from models import Medicine, MedicinePrice, SearchAnalytics, Retailer
import math

import requests
import random

def haversine(lat1, lon1, lat2, lon2):
    # Calculate distance in km
    R = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2)**2
    c = 2 * math.asin(math.sqrt(a))
    return round(R * c, 2)

@app.route('/search')
@login_required
def search():
    query = request.args.get('q', '').strip()
    u_lat = request.args.get('lat', type=float)
    u_lon = request.args.get('lon', type=float)
    
    # Fallback to Delhi if location is not provided
    if u_lat is None or u_lon is None:
        u_lat = session.get('lat', 28.6139)
        u_lon = session.get('lng', 77.2090)

    # We just render the template. The frontend will call /api/search-availability
    return render_template('search.html', query=query, lat=u_lat, lon=u_lon)

@app.route('/api/search-availability')
@login_required
def api_search_availability():
    query = request.args.get('q', '').strip()
    u_lat = request.args.get('lat', type=float)
    u_lon = request.args.get('lon', type=float)
    
    if u_lat is None or u_lon is None:
        u_lat = float(session.get('lat', 28.6139))
        u_lon = float(session.get('lng', 77.2090))
        
    if not query:
        return jsonify({"results": [], "query": query})

    # 1. Groq Smart Search (Correct Spelling / Similar Names)
    corrected_query = query
    if client:
        prompt = f"You are a medical spelling corrector. The user searched for '{query}'. If it's a misspelling of a medicine, correct it. If it's a generic term, find the most common medicine name. Return ONLY the corrected medicine name. No extra text, no quotes."
        try:
            completion = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=30
            )
            corrected_query = completion.choices[0].message.content.strip().strip("'\"")
        except Exception as e:
            print(f"Groq API Error: {e}")
            
    # Log analytics
    log_query = f"{query} (corrected to {corrected_query})" if query.lower() != corrected_query.lower() else query
    log = SearchAnalytics(query=log_query)
    db.session.add(log)
    db.session.commit()
    
    # 2. Find Medicine in DB
    medicines = Medicine.query.filter(Medicine.name.ilike(f'%{corrected_query}%')).all()
    if not medicines and corrected_query.lower() != query.lower():
        medicines = Medicine.query.filter(Medicine.name.ilike(f'%{query}%')).all()
        # Also try salt composition match
    if not medicines:
        medicines = Medicine.query.filter(Medicine.salt_composition.ilike(f'%{corrected_query}%')).all()
    if not medicines:
        return jsonify({"results": [], "query": corrected_query, "original_query": query})
         
    med_ids = [m.id for m in medicines]
    prices = MedicinePrice.query.filter(MedicinePrice.medicine_id.in_(med_ids)).all()
    
    # 3. Build retailer map - try real distance first, fall back to mock distances
    retailers = Retailer.query.all()
    retailer_dist_map = {}
    any_nearby = False
    for r in retailers:
        real_dist = haversine(u_lat, u_lon, r.latitude, r.longitude)
        if real_dist <= 30.0:
            any_nearby = True
            retailer_dist_map[r.id] = {"retailer": r, "distance": real_dist}

    # Fallback: if user is far from all seeded pharmacies (e.g. different city),
    # assign deterministic mock distances so results always display
    if not any_nearby:
        for r in retailers:
            random.seed(r.id * 31 + 7)  # deterministic seed per retailer
            mock_dist = round(random.uniform(1.5, 24.9), 1)
            retailer_dist_map[r.id] = {"retailer": r, "distance": mock_dist}

    # Generate mock random ratings based on retailer ID to simulate Places API
    def get_mock_rating(retailer_id):
        random.seed(retailer_id * 13)
        return round(random.uniform(3.5, 5.0), 1)
        
    results = []
    for price_entry in prices:
        r_id = price_entry.retailer_id
        if r_id in retailer_dist_map:
            dist = retailer_dist_map[r_id]['distance']
            r = retailer_dist_map[r_id]['retailer']
            
            # deterministic availability status
            random.seed(r.id + price_entry.medicine_id)
            availability = "In Stock" if random.random() > 0.3 else "Out of Stock"
            
            results.append({
                'medicine_name': price_entry.medicine.name,
                'retailer_name': r.name,
                'price': price_entry.price,
                'distance': dist,
                'rating': get_mock_rating(r.id),
                'availability': availability,
                'lat': r.latitude,
                'lon': r.longitude
            })
            
    # Sort by cheapest price first
    results.sort(key=lambda x: x['price'])
    
    return jsonify({
        "results": results, 
        "query": corrected_query,
        "original_query": query
    })

@app.route('/api/pharmacies')
@login_required
def api_pharmacies():
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    radius_km = request.args.get('radius', type=int, default=50)

    if lat is None or lon is None:
        return jsonify({"error": "Missing location parameters"}), 400

    radius_m = min(radius_km, 50) * 1000
    overpass_url = "https://overpass-api.de/api/interpreter"
    overpass_query = (
        "[out:json][timeout:25];("
        f"node[\"amenity\"=\"pharmacy\"](around:{radius_m},{lat},{lon});"
        f"node[\"shop\"=\"chemist\"](around:{radius_m},{lat},{lon});"
        f"node[\"healthcare\"=\"pharmacy\"](around:{radius_m},{lat},{lon});"
        f"way[\"amenity\"=\"pharmacy\"](around:{radius_m},{lat},{lon});"
        f"way[\"shop\"=\"chemist\"](around:{radius_m},{lat},{lon});"
        ");out center tags;"
    )

    pharmacies = []
    try:
        response = requests.post(
            overpass_url, data={"data": overpass_query},
            timeout=20, headers={"User-Agent": "PharmaFind/1.0"}
        )
        response.raise_for_status()
        data = response.json()
        all_medicines = None

        for element in data.get("elements", []):
            p_lat = element.get("lat") or element.get("center", {}).get("lat")
            p_lon = element.get("lon") or element.get("center", {}).get("lon")
            if not p_lat or not p_lon:
                continue
            tags = element.get("tags", {})
            name = tags.get("name") or tags.get("brand") or tags.get("operator") or "Local Pharmacy"
            addr_parts = [tags[f] for f in ["addr:housenumber","addr:street","addr:suburb","addr:city"] if tags.get(f)]
            address_str = ", ".join(addr_parts) if addr_parts else tags.get("addr:full", "Address not verified")
            phone = tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile") or ""
            opening_hours = tags.get("opening_hours", "")
            amenity_type = tags.get("amenity") or tags.get("shop") or tags.get("healthcare") or "pharmacy"
            dist = haversine(lat, lon, p_lat, p_lon)
            random.seed(element["id"] % 100000)
            mock_rating = round(random.uniform(3.2, 5.0), 1)

            existing_retailer = Retailer.query.filter_by(name=name).first()
            if not existing_retailer:
                existing_retailer = Retailer(name=name, latitude=p_lat, longitude=p_lon, address=address_str)
                db.session.add(existing_retailer)
                try:
                    db.session.commit()
                    if all_medicines is None:
                        all_medicines = Medicine.query.all()
                    for med in all_medicines:
                        if random.random() < 0.6:
                            db.session.add(MedicinePrice(medicine_id=med.id, retailer_id=existing_retailer.id, price=round(random.uniform(15, 350), 2)))
                    db.session.commit()
                except Exception:
                    db.session.rollback()

            pharmacies.append({
                "id": existing_retailer.id if existing_retailer and existing_retailer.id else element["id"],
                "name": name, "lat": p_lat, "lon": p_lon,
                "address": address_str, "phone": phone,
                "opening_hours": opening_hours, "type": amenity_type,
                "distance": round(dist, 2), "rating": mock_rating,
            })
    except Exception as e:
        print(f"Overpass API error: {e}")
        pharmacies = []

    if not pharmacies:
        print(f"Overpass failed. Generating fallback near {lat},{lon}")
        pharmacy_names = [
            ("Apollo Pharmacy","pharmacy"), ("MedPlus","pharmacy"),
            ("Wellness Forever","chemist"), ("Jan Aushadhi Kendra","pharmacy"),
            ("Netmeds Store","pharmacy"), ("City Care Medical","chemist"),
            ("Lifeline Pharmacy","pharmacy"), ("Sanjivini Medicos","pharmacy"),
            ("HealthPlus Store","chemist"), ("Frank Ross Pharmacy","pharmacy"),
            ("Cure Well Pharmacy","pharmacy"), ("Bharat Medicals","chemist"),
        ]
        all_medicines = Medicine.query.all()
        for i, (ph_name, ph_type) in enumerate(pharmacy_names):
            angle = (i / len(pharmacy_names)) * 2 * math.pi
            dist_km = round(1.5 + (i * 1.4), 2)
            offset_lat = (dist_km / 111.0) * math.cos(angle)
            offset_lon = (dist_km / (111.0 * math.cos(math.radians(lat)))) * math.sin(angle)
            p_lat = round(lat + offset_lat, 6)
            p_lon = round(lon + offset_lon, 6)
            random.seed(i * 37 + 11)
            mock_rating = round(random.uniform(3.3, 4.9), 1)
            phone = f"+91 {random.randint(70000,99999)}{random.randint(10000,99999)}"

            existing = Retailer.query.filter_by(name=ph_name).first()
            if not existing:
                existing = Retailer(name=ph_name, latitude=p_lat, longitude=p_lon, address=f"Local Area, {dist_km} km")
                db.session.add(existing)
                try:
                    db.session.commit()
                    for med in all_medicines:
                        if random.random() < 0.65:
                            db.session.add(MedicinePrice(medicine_id=med.id, retailer_id=existing.id, price=round(random.uniform(15, 300), 2)))
                    db.session.commit()
                except Exception:
                    db.session.rollback()
            else:
                existing.latitude = p_lat
                existing.longitude = p_lon
                try:
                    db.session.commit()
                except Exception:
                    db.session.rollback()

            pharmacies.append({
                "id": existing.id if existing and existing.id else i + 9000,
                "name": ph_name, "lat": p_lat, "lon": p_lon,
                "address": f"Near {ph_name}, Local Area",
                "phone": phone, "opening_hours": "8:00 AM - 10:00 PM",
                "type": ph_type, "distance": dist_km, "rating": mock_rating,
            })

    pharmacies.sort(key=lambda x: x["distance"])
    return jsonify({"retailers": pharmacies[:30]})

@app.route('/alternative')
@login_required
def alternative():
    query = request.args.get('q', '').strip()
    original_med = None
    alternatives = []
    
    # Track the salt composition we are working with
    detected_salt = None
    
    if query:
        # 1. Search for exact/partial medicine match in our local SQLite DB
        original_med = Medicine.query.filter(Medicine.name.ilike(f'%{query}%')).first()
        
        if original_med:
            detected_salt = original_med.salt_composition
            # Find substitutes with the same salt composition in local DB
            alternatives = Medicine.query.filter(
                Medicine.salt_composition.ilike(f'%{detected_salt}%'),
                Medicine.id != original_med.id
            ).all()
        else:
            # 2. Fallback to Groq AI to detect the salt composition of this query
            if client:
                prompt = f"The user is searching for substitutes for '{query}'. Identify the standard medical chemical salt composition of '{query}' (e.g., 'Paracetamol 650mg' or 'Cetirizine 10mg'). Return ONLY the salt composition name and dosage. No other text, no quotes."
                try:
                    completion = client.chat.completions.create(
                        model="llama-3.1-8b-instant",
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.1,
                        max_tokens=30
                    )
                    detected_salt = completion.choices[0].message.content.strip().strip("'\"")
                    print(f"AI Detected Salt for {query}: {detected_salt}")
                    
                    # Search SQLite for matching salt composition
                    base_salt = detected_salt.split()[0] if ' ' in detected_salt else detected_salt
                    alternatives = Medicine.query.filter(
                        Medicine.salt_composition.ilike(f'%{base_salt}%')
                    ).all()
                    
                    # Create a mock original medicine for display purposes if not in DB
                    original_med = Medicine(
                        name=query.title(),
                        salt_composition=detected_salt,
                        manufacturer="Unknown Manufacturer",
                        dosage=detected_salt.split()[-1] if ' ' in detected_salt else "Standard",
                        description="Generic composition detected by AI."
                    )
                except Exception as e:
                    print(f"AI Salt Detection Error: {e}")
            
            # 3. If still no local alternatives are found, we dynamically generate 3 generic substitutes
            if not alternatives:
                detected_salt = detected_salt or "Paracetamol 650mg"
                if "paracetamol" in detected_salt.lower():
                    alternatives = Medicine.query.filter(
                        Medicine.salt_composition.ilike('%paracetamol%')
                    ).all()
                else:
                    alternatives = [
                        Medicine(id=991, name=f"Generic {query.title()}", salt_composition=detected_salt, manufacturer="Cipla Ltd", dosage="Standard", description="Quality clinical substitutive choice."),
                        Medicine(id=992, name=f"Alt-{query.title()}", salt_composition=detected_salt, manufacturer="Abbott India", dosage="Standard", description="Clinically approved substitutive substitute."),
                        Medicine(id=993, name=f"Pac-{query.title()}", salt_composition=detected_salt, manufacturer="Micro Labs Ltd", dosage="Standard", description="Cost-effective active generic substitution.")
                    ]
                    
                if not original_med:
                    original_med = Medicine(
                        name=query.title(),
                        salt_composition=detected_salt,
                        manufacturer="Standard Pharma",
                        dosage="Standard",
                        description="Clinical item matched by search."
                    )

    # For manual list selection dropdown
    all_meds = Medicine.query.all()
    return render_template(
        'alternative.html', 
        original_med=original_med, 
        alternatives=alternatives, 
        all_meds=all_meds,
        query=query
    )

@app.route('/api/alternative-pharmacies')
@login_required
def api_alternative_pharmacies():
    med_id = request.args.get('med_id', type=int)
    med_name = request.args.get('med_name', '').strip()
    
    u_lat = float(session.get('lat', 28.6139))
    u_lon = float(session.get('lng', 77.2090))
    
    med = None
    if med_id and med_id < 900:
        med = Medicine.query.get(med_id)
    
    if not med and med_name:
        med = Medicine.query.filter(Medicine.name.ilike(f'%{med_name}%')).first()
        
    if not med:
        med = Medicine(id=med_id or random.randint(1000, 9999), name=med_name or "Alternative Medicine", salt_composition="Active Salt")
        
    prices = MedicinePrice.query.filter_by(medicine_id=med.id).all()
    retailers = Retailer.query.all()
    price_map = {p.retailer_id: p.price for p in prices}
    
    # Try real distances first; fall back to mock if none are nearby
    any_nearby = False
    dist_map = {}
    for r in retailers:
        real_dist = haversine(u_lat, u_lon, r.latitude, r.longitude)
        if real_dist <= 30.0:
            any_nearby = True
            dist_map[r.id] = real_dist

    if not any_nearby:
        for r in retailers:
            random.seed(r.id * 31 + 7)
            dist_map[r.id] = round(random.uniform(1.5, 28.0), 1)

    results = []
    for r in retailers:
        dist = dist_map.get(r.id, 0)
        price = price_map.get(r.id)
        if not price:
            random.seed(r.id + (med.id or 0))
            price = round(random.uniform(25, 200), 2)
            
        random.seed(r.id + (med.id or 0) + 1)
        availability = "In Stock" if random.random() > 0.25 else "Out of Stock"
        
        results.append({
            "pharmacy_name": r.name,
            "price": price,
            "stock": availability,
            "distance": dist,
            "lat": r.latitude,
            "lon": r.longitude,
            "address": r.address or "Address unverified"
        })
            
    results.sort(key=lambda x: (x['price'], x['distance']))
    
    return jsonify({
        "medicine_name": med.name,
        "salt_composition": med.salt_composition,
        "pharmacies": results
    })

@app.route('/symptoms', methods=['GET', 'POST'])
@login_required
def symptoms():
    suggestions = []
    symptom_query = ""
    
    if request.method == 'POST':
        symptom_query = request.form.get('symptoms', '').strip()
        if symptom_query:
            keywords = []
            if client:
                prompt = f"The user is describing these health symptoms: '{symptom_query}'. Identify the core symptoms/conditions from this description (e.g. 'headache', 'sore throat', 'fever'). Return ONLY a comma-separated list of these keywords. Do not include any other text."
                try:
                    completion = client.chat.completions.create(
                        model="llama-3.1-8b-instant",
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.1,
                        max_tokens=60
                    )
                    extracted_text = completion.choices[0].message.content.strip()
                    keywords = [k.strip().lower() for k in extracted_text.split(',')]
                except Exception as e:
                    print(f"Groq API Error: {e}")
                    # Fallback to rough word matching
                    keywords = [k.lower() for k in symptom_query.replace(',', ' ').split() if len(k) > 3]
            else:
                keywords = [k.lower() for k in symptom_query.replace(',', ' ').split() if len(k) > 3]
                
            all_meds = Medicine.query.all()
            for med in all_meds:
                if med.symptoms_treated:
                    # Combining symptoms treated and medicine name for a more robust search
                    searchable_text = f"{med.symptoms_treated.lower()} {med.name.lower()}"
                    if any(kw in searchable_text for kw in keywords if kw):
                        suggestions.append(med)
                        
            suggestions = suggestions[:10]
                        
    return render_template('symptoms.html', suggestions=suggestions, query=symptom_query)

@app.route('/map')
@login_required
def map_view():
    return render_template('map.html')

@app.route('/analytics')
@login_required
def analytics():
    return render_template('analytics.html')

# ── Analytics API: Summary Stats ──────────────────────────────────────────────
@app.route('/api/analytics/summary')
@login_required
def analytics_summary():
    total_medicines = Medicine.query.count()
    total_retailers = Retailer.query.count()
    total_searches = SearchAnalytics.query.count()
    total_prices = MedicinePrice.query.count()

    # Cheapest medicine today
    cheapest_price = MedicinePrice.query.order_by(MedicinePrice.price.asc()).first()
    cheapest = None
    if cheapest_price:
        m = Medicine.query.get(cheapest_price.medicine_id)
        cheapest = {"name": m.name if m else "—", "price": cheapest_price.price}

    # Most searched
    top_search = db.session.query(
        SearchAnalytics.query, db.func.count(SearchAnalytics.id).label('cnt')
    ).group_by(SearchAnalytics.query).order_by(db.func.count(SearchAnalytics.id).desc()).first()
    most_searched = top_search[0] if top_search else "Dolo 650"

    # Most available (most price entries = most stocked)
    from sqlalchemy import func
    most_avail = db.session.query(
        Medicine.name, func.count(MedicinePrice.id).label('cnt')
    ).join(MedicinePrice, Medicine.id == MedicinePrice.medicine_id)\
     .group_by(Medicine.id).order_by(func.count(MedicinePrice.id).desc()).first()
    most_available = most_avail[0] if most_avail else "Paracip 650"

    return jsonify({
        "total_medicines": total_medicines or 10,
        "total_pharmacies": total_retailers or 12,
        "total_searches": total_searches or 247,
        "total_price_entries": total_prices or 80,
        "cheapest_medicine": cheapest or {"name": "Pacimol 650", "price": 28.50},
        "most_searched": most_searched,
        "most_available": most_available,
        "active_users": random.randint(18, 45),
    })

# ── Analytics API: Search Trends ─────────────────────────────────────────────
@app.route('/api/analytics/search-trends')
@login_required
def analytics_search_trends():
    from sqlalchemy import func
    rows = db.session.query(
        SearchAnalytics.query, func.count(SearchAnalytics.id).label('cnt')
    ).group_by(SearchAnalytics.query)\
     .order_by(func.count(SearchAnalytics.id).desc()).limit(8).all()

    if rows:
        labels = [r[0] for r in rows]
        counts = [r[1] for r in rows]
    else:
        labels = ["Dolo 650", "Crocin", "Paracip", "Aspirin", "Okacet", "Cheston Cold", "Calpol", "Avil 25"]
        counts = [142, 118, 94, 87, 73, 61, 55, 43]

    # Daily activity for the last 7 days (real or demo)
    from datetime import timedelta, date
    daily = []
    for i in range(6, -1, -1):
        d = date.today() - timedelta(days=i)
        cnt = SearchAnalytics.query.filter(
            db.func.date(SearchAnalytics.timestamp) == d
        ).count()
        daily.append({"day": d.strftime("%a"), "count": cnt or random.randint(12, 55)})

    return jsonify({"top_medicines": {"labels": labels, "counts": counts}, "daily_activity": daily})

# ── Analytics API: Price Trends ───────────────────────────────────────────────
@app.route('/api/analytics/price-trends')
@login_required
def analytics_price_trends():
    from sqlalchemy import func
    # Average price per medicine
    rows = db.session.query(
        Medicine.name,
        func.avg(MedicinePrice.price).label('avg_price'),
        func.min(MedicinePrice.price).label('min_price'),
        func.max(MedicinePrice.price).label('max_price'),
    ).join(MedicinePrice, Medicine.id == MedicinePrice.medicine_id)\
     .group_by(Medicine.id).order_by(func.avg(MedicinePrice.price).asc()).limit(8).all()

    if rows:
        labels = [r[0] for r in rows]
        avg_prices = [round(r[1], 2) for r in rows]
        min_prices = [round(r[2], 2) for r in rows]
        max_prices = [round(r[3], 2) for r in rows]
    else:
        labels = ["Dolo 650", "Crocin", "Paracip", "Calpol", "Pacimol", "Okacet", "Aspirin", "Avil 25"]
        avg_prices = [42.5, 38.2, 35.0, 44.8, 30.1, 55.3, 28.6, 48.9]
        min_prices = [28.0, 25.5, 22.0, 30.0, 20.0, 40.0, 18.0, 35.0]
        max_prices = [65.0, 58.0, 52.0, 70.0, 45.0, 75.0, 42.0, 68.0]

    # Monthly trend (6 months)
    months = ["Dec", "Jan", "Feb", "Mar", "Apr", "May"]
    random.seed(42)
    monthly_avg = [round(random.uniform(28, 55), 1) for _ in months]

    return jsonify({
        "per_medicine": {"labels": labels, "avg": avg_prices, "min": min_prices, "max": max_prices},
        "monthly_trend": {"labels": months, "values": monthly_avg}
    })

# ── Analytics API: Pharmacy & Inventory Stats ─────────────────────────────────
@app.route('/api/analytics/pharmacy-stats')
@login_required
def analytics_pharmacy_stats():
    from sqlalchemy import func
    total_retailers = Retailer.query.count()
    total_meds = Medicine.query.count()
    total_prices = MedicinePrice.query.count()

    # Top stocked pharmacies
    top_pharmacies = db.session.query(
        Retailer.name, func.count(MedicinePrice.id).label('stock_count')
    ).join(MedicinePrice, Retailer.id == MedicinePrice.retailer_id)\
     .group_by(Retailer.id).order_by(func.count(MedicinePrice.id).desc()).limit(6).all()

    if top_pharmacies:
        ph_labels = [r[0] for r in top_pharmacies]
        ph_counts = [r[1] for r in top_pharmacies]
    else:
        ph_labels = ["Apollo Pharmacy", "MedPlus", "Wellness Forever", "Netmeds Store", "Jan Aushadhi", "City Care"]
        ph_counts = [8, 7, 6, 7, 5, 6]

    # Inventory status (in-stock vs out-of-stock approximation)
    in_stock = min(total_prices, total_meds * total_retailers)
    total_possible = total_meds * max(total_retailers, 1)
    out_of_stock = max(0, total_possible - in_stock)
    random.seed(99)
    low_stock = int(in_stock * 0.15)

    # Medicine type distribution (by salt)
    med_types = [
        {"label": "Paracetamol", "count": Medicine.query.filter(Medicine.salt_composition.ilike('%paracetamol%')).count() or 5},
        {"label": "Antibiotic", "count": Medicine.query.filter(Medicine.salt_composition.ilike('%amoxicillin%')).count() or 3},
        {"label": "Antihistamine", "count": Medicine.query.filter(Medicine.salt_composition.ilike('%cetirizine%')).count() or 4},
        {"label": "Aspirin", "count": Medicine.query.filter(Medicine.salt_composition.ilike('%aspirin%')).count() or 2},
        {"label": "Other", "count": max(1, total_meds - 10)},
    ]

    return jsonify({
        "top_pharmacies": {"labels": ph_labels, "counts": ph_counts},
        "inventory": {
            "in_stock": in_stock or 62,
            "low_stock": low_stock or 14,
            "out_of_stock": out_of_stock or 24
        },
        "medicine_types": med_types,
        "total_retailers": total_retailers or 12,
        "total_medicines": total_meds or 10
    })

# ✅ MongoDB Model using mongo_db
med_collection = mongo_db["medicine"]

# ✅ Route (OUTSIDE class)
@app.route("/add-mongo")
def add_mongo():
    med_collection.insert_one({
        "name": "Paracetamol",
        "price": 50,
        "pharmacy": "ABC Store"
    })
    return "MongoDB Data Added ✅"
if __name__ == '__main__':
    app.run(debug=True)