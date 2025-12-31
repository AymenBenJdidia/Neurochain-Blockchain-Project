from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from models.user import Patient, MRIScan
from services.ml_processor import process_scan
from services.blockchain_service import (
    store_on_blockchain, 
    verify_scan_integrity,
    get_blockchain_scan_data
)
from extensions import db
import os
from datetime import datetime
import json

bp = Blueprint('doctor', __name__, url_prefix='/doctor')

@bp.before_request
@login_required
def check_doctor_role():
    if current_user.role != 'doctor':
        flash('Access denied', 'danger')
        return redirect(url_for('patient.dashboard'))

@bp.route('/dashboard')
def dashboard():
    patients = Patient.query.all()
    total_patients = len(patients)
    total_scans = MRIScan.query.count()
    high_risk_scans = MRIScan.query.filter_by(risk_level='high').count()
    
    return render_template('doctor/dashboard.html',
                         patients=patients,
                         total_patients=total_patients,
                         total_scans=total_scans,
                         high_risk_scans=high_risk_scans)

@bp.route('/patients')
def patient_list():
    patients = Patient.query.all()
    return render_template('doctor/patient_list.html', patients=patients)

@bp.route('/upload-scan', methods=['GET', 'POST'])
def upload_scan():
    if request.method == 'POST':
        patient_id = request.form.get('patient_id')
        scan_type = request.form.get('scan_type')
        file = request.files.get('nifti_file')
        
        if not file or not patient_id or not scan_type:
            flash('Please select a patient, scan type, and file', 'danger')
            return redirect(url_for('doctor.upload_scan'))
        
        if scan_type not in ['left', 'right']:
            flash('Invalid scan type. Must be "left" or "right"', 'danger')
            return redirect(url_for('doctor.upload_scan'))
        
        filename = secure_filename(file.filename)
        if not filename.lower().endswith(('.nii', '.nii.gz')):
            flash('Invalid file type. Please upload a .nii or .nii.gz file', 'danger')
            return redirect(url_for('doctor.upload_scan'))
        
        try:
            patient = Patient.query.get(patient_id)
            if not patient:
                flash('Patient not found', 'danger')
                return redirect(url_for('doctor.upload_scan'))
            
            doctor_eth_address = current_user.ethereum_address
            patient_eth_address = patient.user.ethereum_address
            
            if not doctor_eth_address:
                flash('Doctor not registered on blockchain. Please contact administrator.', 'danger')
                return redirect(url_for('doctor.upload_scan'))
            
            if not patient_eth_address:
                flash('Patient not registered on blockchain. Please contact administrator.', 'danger')
                return redirect(url_for('doctor.upload_scan'))
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{scan_type}_{filename}"
            
            upload_dir = 'static/uploads'
            os.makedirs(upload_dir, exist_ok=True)
            
            filepath = os.path.join(upload_dir, filename)
            file.save(filepath)
            
            print(f"File saved to: {filepath}")
            
            scan = MRIScan(
                patient_id=patient_id,
                nifti_file_path=filepath,
                scan_type=scan_type,
            )
            db.session.add(scan)
            db.session.flush()
            
            print(f"Scan record created with ID: {scan.id}")
            print("Processing scan with ML model...")
            results = process_scan(filepath, scan_type)
            print(f"ML processing complete: {results}")
            
            scan.anterior_volume = results['anterior_volume']
            scan.posterior_volume = results['posterior_volume']
            scan.asymmetry_index = results['asymmetry_index']
            scan.surface_area_anterior = results.get('surface_area_anterior')
            scan.surface_area_posterior = results.get('surface_area_posterior')
            scan.mean_intensity_anterior = results.get('mean_intensity_anterior')
            scan.mean_intensity_posterior = results.get('mean_intensity_posterior')
            scan.image_hash = results['image_hash']
            scan.segmentation_hash = results.get('segmentation_hash')
            scan.segmentation_file_path = results.get('segmentation_path')
            scan.visualization_path = results.get('visualization_path')
            scan.mesh_file_path = results.get('3d_model_path')
            
            if scan.asymmetry_index > 0.15 or scan.anterior_volume < 2500 or scan.posterior_volume < 2500:
                scan.risk_level = 'high'
                scan.diagnosis = 'Possible hippocampal atrophy detected. Further evaluation recommended.'
            elif scan.asymmetry_index > 0.10 or scan.anterior_volume < 3000 or scan.posterior_volume < 3000:
                scan.risk_level = 'medium'
                scan.diagnosis = 'Moderate asymmetry observed. Monitor closely.'
            else:
                scan.risk_level = 'low'
                scan.diagnosis = 'Hippocampus volumes within normal range.'
            
            print(f"Risk assessment complete: {scan.risk_level}")
            print("Storing scan on blockchain...")
            
            blockchain_result = store_on_blockchain(
                doctor_address=doctor_eth_address,
                patient_address=patient_eth_address,
                scan_type=scan_type,
                anterior_volume=scan.anterior_volume,
                posterior_volume=scan.posterior_volume,
                asymmetry_index=scan.asymmetry_index,
                image_hash=scan.image_hash,
                segmentation_hash=scan.segmentation_hash or ""
            )
            
            print(f"Blockchain storage complete: {blockchain_result}")
            
            scan.blockchain_tx_hash = blockchain_result['tx_hash']
            scan.blockchain_scan_id = blockchain_result['scan_id']
            
            db.session.commit()
            
            flash(f'Scan processed successfully! Risk Level: {scan.risk_level.upper()}', 'success')
            flash(f'Blockchain TX: {blockchain_result["tx_hash"][:20]}...', 'info')
            return redirect(url_for('doctor.view_scan', scan_id=scan.id))
            
        except Exception as e:
            db.session.rollback()
            print(f"Error in upload_scan: {str(e)}")
            import traceback
            traceback.print_exc()
            flash(f'Error processing scan: {str(e)}', 'danger')
            return redirect(url_for('doctor.upload_scan'))
    
    patients = Patient.query.all()
    return render_template('doctor/upload_scan.html', patients=patients)

@bp.route('/scan/<int:scan_id>')
def view_scan(scan_id):
    scan = MRIScan.query.get_or_404(scan_id)
    
    # Perform verification when viewing scan
    verification_results = None
    if scan.blockchain_tx_hash and scan.image_hash:
        try:
            verification_results = verify_scan_integrity(scan)
            print(f"Verification results: {verification_results}")
        except Exception as e:
            print(f"Verification error: {str(e)}")
            flash(f'Could not verify scan integrity: {str(e)}', 'warning')
    
    return render_template('doctor/scan_detail.html', 
                         scan=scan, 
                         verification=verification_results)

@bp.route('/scan/<int:scan_id>/verify')
def verify_scan(scan_id):
    """Enhanced API endpoint to verify scan integrity with detailed results and blockchain data"""
    scan = MRIScan.query.get_or_404(scan_id)
    
    try:
        # Perform comprehensive verification
        verification_results = verify_scan_integrity(scan)
        
        # Add additional metadata for frontend display
        verification_results['scan_info'] = {
            'id': scan.id,
            'scan_type': scan.scan_type,
            'scan_date': scan.scan_date.isoformat() if scan.scan_date else None,
            'risk_level': scan.risk_level
        }
        
        # Retrieve comprehensive blockchain data if blockchain_scan_id exists
        if scan.blockchain_scan_id:
            try:
                blockchain_data = get_blockchain_scan_data(
                    scan.blockchain_scan_id,
                    current_user.ethereum_address
                )
                
                if blockchain_data:
                    # Enrich with additional context
                    blockchain_data['local_data'] = {
                        'anterior_volume': float(scan.anterior_volume) if scan.anterior_volume else None,
                        'posterior_volume': float(scan.posterior_volume) if scan.posterior_volume else None,
                        'asymmetry_index': float(scan.asymmetry_index) if scan.asymmetry_index else None,
                        'scan_type': scan.scan_type,
                        'image_hash': scan.image_hash,
                        'segmentation_hash': scan.segmentation_hash
                    }
                    
                    # Calculate data consistency
                    consistency_checks = {
                        'image_hash': blockchain_data.get('image_hash') == scan.image_hash,
                        'scan_type': blockchain_data.get('scan_type') == scan.scan_type,
                        'measurements_close': True  # Detailed check needed
                    }
                    
                    blockchain_data['consistency_checks'] = consistency_checks
                    
                    # Add enriched blockchain data to verification results
                    verification_results['blockchain_data'] = blockchain_data
            except Exception as bc_error:
                print(f"Error retrieving blockchain data: {str(bc_error)}")
                # Continue with verification even if blockchain data retrieval fails
        
        # Calculate match percentages for measurements
        if verification_results.get('blockchain_data'):
            bc_data = verification_results['blockchain_data']
            
            # Calculate measurement accuracy
            measurements_accuracy = []
            if scan.anterior_volume and bc_data.get('anterior_volume'):
                diff = abs(float(scan.anterior_volume) -float( bc_data['anterior_volume'])) / scan.anterior_volume * 100
                measurements_accuracy.append(100 - diff)
            if scan.posterior_volume and bc_data.get('posterior_volume'):
                diff = abs(float(scan.posterior_volume) - float(bc_data['posterior_volume'])) / scan.posterior_volume * 100
                measurements_accuracy.append(100 - diff)
            
            if measurements_accuracy:
                verification_results['measurement_accuracy'] = sum(measurements_accuracy) / len(measurements_accuracy)
        
        # Add timestamp
        verification_results['verification_timestamp'] = datetime.now().isoformat()
        
        return jsonify({
            'success': True,
            'verification': verification_results
        })
        
    except Exception as e:
        import traceback
        print(f"Verification error for scan {scan_id}: {str(e)}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e),
            'details': 'Unable to connect to blockchain or retrieve verification data'
        }), 500

@bp.route('/scan/<int:scan_id>/blockchain-data')
def get_blockchain_data(scan_id):
    """Enhanced API endpoint to get blockchain data for a scan"""
    scan = MRIScan.query.get_or_404(scan_id)
    
    if not scan.blockchain_scan_id:
        return jsonify({
            'success': False,
            'error': 'No blockchain record found for this scan'
        }), 404

    try:
        # Retrieve comprehensive blockchain data
        blockchain_data = get_blockchain_scan_data(
            scan.blockchain_scan_id,
            current_user.ethereum_address
        )
        
        
        if blockchain_data:
            # Enrich with additional context
            blockchain_data['local_data'] = {
                'anterior_volume': float(scan.anterior_volume) if scan.anterior_volume else None,
                'posterior_volume': float(scan.posterior_volume) if scan.posterior_volume else None,
                'asymmetry_index': float(scan.asymmetry_index) if scan.asymmetry_index else None,
                'scan_type': scan.scan_type,
                'image_hash': scan.image_hash,
                'segmentation_hash': scan.segmentation_hash
            }
            
            # Calculate data consistency
            consistency_checks = {
                'image_hash': blockchain_data.get('image_hash') == scan.image_hash,
                'scan_type': blockchain_data.get('scan_type') == scan.scan_type,
                'measurements_close': True  # Detailed check needed
            }
            
            blockchain_data['consistency_checks'] = consistency_checks
            
            return jsonify({
                'success': True,
                'blockchain_data': blockchain_data,
                'retrieved_at': datetime.now().isoformat()
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Could not retrieve blockchain data'
            }), 500
            
    except Exception as e:
        import traceback
        print(f"Blockchain data retrieval error for scan {scan_id}: {str(e)}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e),
            'details': 'Blockchain connection failed or data not accessible'
        }), 500


@bp.route('/scan/<int:scan_id>/mesh')
def get_scan_mesh(scan_id):
    scan = MRIScan.query.get_or_404(scan_id)
    if not scan.mesh_file_path:
        return jsonify({'error': 'Mesh not available'}), 404
    
    mesh_path = os.path.join(scan.mesh_file_path)
    try:
        with open(mesh_path, 'r') as f:
            mesh_data = json.load(f)
        return jsonify(mesh_data)
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
@bp.route('/scan/<int:scan_id>/verification-history')
def verification_history(scan_id):
    """Get history of verification attempts (if you want to track this)"""
    scan = MRIScan.query.get_or_404(scan_id)
    
    # This would require a new model to track verification history
    # For now, return basic info
    return jsonify({
        'success': True,
        'scan_id': scan.id,
        'blockchain_tx_hash': scan.blockchain_tx_hash,
        'last_verified': None,  # Could track this in database
        'verification_count': 0  # Could track this too
    })