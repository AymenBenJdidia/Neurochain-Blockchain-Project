from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required
from models.user import User, Patient, Doctor
from services.blockchain_service import assign_ethereum_address,register_user_on_blockchain
from extensions import db
from datetime import datetime

bp = Blueprint('auth', __name__, url_prefix='/auth')

@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user)
            flash('Login successful!', 'success')
            
            # Redirect based on role
            if user.role == 'patient':
                return redirect(url_for('patient.dashboard'))
            else:
                return redirect(url_for('doctor.dashboard'))
        else:
            flash('Invalid email or password', 'danger')
    
    return render_template('auth/login.html')

@bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role')
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        
        # Check if user exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('auth.register'))
        
        try:
            # Assign Ethereum address
            eth_address = assign_ethereum_address(None)
            
            # Create user
            user = User(email=email, role=role, ethereum_address=eth_address)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()
            
            # Register on blockchain
            try:
                tx_hash = register_user_on_blockchain(
                    user_address=eth_address,
                    user_email=email,
                    user_type=role
                )
                print(f"User registered on blockchain: {tx_hash}")
            except Exception as bc_error:
                print(f"Blockchain registration warning: {str(bc_error)}")
                # Continue with DB registration even if blockchain fails
            
            # Create profile based on role
            if role == 'patient':
                dob_str = request.form.get('date_of_birth')
                dob = datetime.strptime(dob_str, '%Y-%m-%d').date()
                
                patient = Patient(
                    user_id=user.id,
                    first_name=first_name,
                    last_name=last_name,
                    date_of_birth=dob,
                    phone=request.form.get('phone'),
                    address=request.form.get('address')
                )
                db.session.add(patient)
            else:
                doctor = Doctor(
                    user_id=user.id,
                    first_name=first_name,
                    last_name=last_name,
                    specialization=request.form.get('specialization'),
                    license_number=request.form.get('license_number'),
                    phone=request.form.get('phone')
                )
                db.session.add(doctor)
            
            db.session.commit()
            flash(f'Registration successful! Your Ethereum address: {eth_address}', 'success')
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Registration failed: {str(e)}', 'danger')
            return redirect(url_for('auth.register'))
    
    return render_template('auth/register.html')


@bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out', 'info')
    return redirect(url_for('auth.login'))


