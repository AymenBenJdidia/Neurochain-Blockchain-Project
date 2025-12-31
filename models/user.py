from extensions import db
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'doctor' or 'patient'
    ethereum_address = db.Column(db.String(42), unique=True)  # Add this
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    patient_profile = db.relationship('Patient', backref='user', uselist=False, lazy=True)
    doctor_profile = db.relationship('Doctor', backref='user', uselist=False, lazy=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<User {self.email}>'
    

class Patient(db.Model):
    __tablename__ = 'patients'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    
    # Relationships
    scans = db.relationship('MRIScan', backref='patient', lazy=True)
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"
    
    def __repr__(self):
        return f'<Patient {self.full_name}>'

class Doctor(db.Model):
    __tablename__ = 'doctors'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    specialization = db.Column(db.String(100))
    license_number = db.Column(db.String(50), unique=True)
    phone = db.Column(db.String(20))
    
    @property
    def full_name(self):
        return f"Dr. {self.first_name} {self.last_name}"
    
    def __repr__(self):
        return f'<Doctor {self.full_name}>'

class MRIScan(db.Model):
    __tablename__ = 'mri_scans'
    
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False)
    scan_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Scan type (left or right hippocampus)
    scan_type = db.Column(db.String(10), nullable=False)  # 'left' or 'right'
    
    # File paths
    nifti_file_path = db.Column(db.String(255), nullable=False)
    segmentation_file_path = db.Column(db.String(255))
    visualization_path = db.Column(db.String(255))  # For 3D model
    
    # Blockchain
    blockchain_tx_hash = db.Column(db.String(66))
    blockchain_scan_id = db.Column(db.Integer)  # ID from smart contract
    image_hash = db.Column(db.String(64))  # SHA256 hash
    segmentation_hash = db.Column(db.String(64))  # Segmentation hash
    
    # Analysis results - Anterior/Posterior instead of Left/Right
    anterior_volume = db.Column(db.Float)
    posterior_volume = db.Column(db.Float)
    asymmetry_index = db.Column(db.Float)
    surface_area_anterior = db.Column(db.Float)
    surface_area_posterior = db.Column(db.Float)
    mean_intensity_anterior = db.Column(db.Float)
    mean_intensity_posterior = db.Column(db.Float)
    mesh_file_path = db.Column(db.String(500))

    
    # Diagnosis
    diagnosis = db.Column(db.Text)
    risk_level = db.Column(db.String(20))  # 'low', 'medium', 'high'
    notes = db.Column(db.Text)
    
    def __repr__(self):
        return f'<MRIScan {self.id} - Patient {self.patient_id} - {self.scan_type}>'