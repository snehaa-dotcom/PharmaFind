from app import app, db
from models import Medicine, Retailer, MedicinePrice
import random

def seed_database():
    with app.app_context():
        # Clear existing data
        db.drop_all()
        db.create_all()

        # Dummy Medicines with rich metadata
        medicines_data = [
            {'name': 'Dolo 650', 'salt': 'Paracetamol 650mg', 'symptoms': 'Fever, Headache, Body pain', 'mfg': 'Micro Labs Ltd', 'dosage': '650mg'},
            {'name': 'Crocin', 'salt': 'Paracetamol 650mg', 'symptoms': 'Fever, Headache', 'mfg': 'GlaxoSmithKline Consumer Healthcare', 'dosage': '650mg'},
            {'name': 'Calpol', 'salt': 'Paracetamol 650mg', 'symptoms': 'Fever, Body pain', 'mfg': 'GlaxoSmithKline Pharmaceuticals Ltd', 'dosage': '650mg'},
            {'name': 'Paracip 650', 'salt': 'Paracetamol 650mg', 'symptoms': 'Fever, Body pain, Headache', 'mfg': 'Cipla Ltd', 'dosage': '650mg'},
            {'name': 'Pacimol 650', 'salt': 'Paracetamol 650mg', 'symptoms': 'Fever, Muscle ache', 'mfg': 'IPCA Laboratories Ltd', 'dosage': '650mg'},
            {'name': 'Cheston Cold', 'salt': 'Cetirizine, Paracetamol, Phenylephrine', 'symptoms': 'Cold, Cough, Fever', 'mfg': 'Cipla Ltd', 'dosage': '10 tablets'},
            {'name': 'Okacet', 'salt': 'Cetirizine', 'symptoms': 'Allergy, Cold', 'mfg': 'Cipla Ltd', 'dosage': '10mg'},
            {'name': 'Avil 25', 'salt': 'Pheniramine maleate', 'symptoms': 'Allergy, Itching', 'mfg': 'Sanofi India Ltd', 'dosage': '25mg'},
            {'name': 'Aspirin', 'salt': 'Acetylsalicylic acid', 'symptoms': 'Headache, Heart attack prevention', 'mfg': 'Bayer India Ltd', 'dosage': '75mg'},
            {'name': 'Disprin', 'salt': 'Acetylsalicylic acid', 'symptoms': 'Headache, Migraine', 'mfg': 'Reckitt Benckiser', 'dosage': '325mg'}
        ]

        medicines = []
        for m in medicines_data:
            med = Medicine(
                name=m['name'], 
                salt_composition=m['salt'], 
                symptoms_treated=m['symptoms'], 
                manufacturer=m['mfg'],
                dosage=m['dosage'],
                description='Highly effective clinical substitute.'
            )
            db.session.add(med)
            medicines.append(med)
        
        db.session.commit()

        # Dummy Retailers (Near some central coordinate, say 28.6139, 77.2090 - New Delhi)
        retailers_data = [
            {'name': 'Apollo Pharmacy', 'lat': 28.6140, 'lon': 77.2095, 'addr': 'Connaught Place'},
            {'name': 'NetMeds Local', 'lat': 28.6135, 'lon': 77.2100, 'addr': 'Janpath'},
            {'name': 'Pharmeasy Store', 'lat': 28.6150, 'lon': 77.2085, 'addr': 'Rajiv Chowk'},
            {'name': 'Wellness Forever', 'lat': 28.6120, 'lon': 77.2080, 'addr': 'Sansad Marg'}
        ]

        retailers = []
        for r in retailers_data:
            ret = Retailer(name=r['name'], latitude=r['lat'], longitude=r['lon'], address=r['addr'])
            db.session.add(ret)
            retailers.append(ret)
        
        db.session.commit()

        # Prices for each medicine at each retailer
        for med in medicines:
            # Base price
            base_price = random.randint(15, 100)
            for ret in retailers:
                # Fluctuate price slightly
                price = base_price + random.uniform(-5, 5)
                price = round(max(5, price), 2) # Ensure price is positive
                mp = MedicinePrice(medicine_id=med.id, retailer_id=ret.id, price=price)
                db.session.add(mp)
        
        db.session.commit()
        print('Database seeded successfully.')

if __name__ == '__main__':
    seed_database()
