from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    gender = db.Column(db.String(10), nullable=False)
    country = db.Column(db.String(50), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

class Medicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    salt_composition = db.Column(db.String(250), nullable=False)
    description = db.Column(db.Text, nullable=True)
    symptoms_treated = db.Column(db.String(250), nullable=True) # comma separated symptoms
    manufacturer = db.Column(db.String(150), nullable=True)
    dosage = db.Column(db.String(50), nullable=True)

class Retailer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    address = db.Column(db.Text, nullable=True)

class MedicinePrice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicine.id'), nullable=False)
    retailer_id = db.Column(db.Integer, db.ForeignKey('retailer.id'), nullable=False)
    price = db.Column(db.Float, nullable=False)

    medicine = db.relationship('Medicine', backref=db.backref('prices', lazy=True))
    retailer = db.relationship('Retailer', backref=db.backref('prices', lazy=True))

class SearchAnalytics(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    query = db.Column(db.String(150), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
