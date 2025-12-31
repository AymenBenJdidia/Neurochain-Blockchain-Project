from flask import Blueprint, render_template, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from models.user import MRIScan
import json
import os

bp = Blueprint('patient', __name__, url_prefix='/patient')

@bp.before_request
@login_required
def check_patient_role():
    if current_user.role != 'patient':
        flash('Access denied', 'danger')
        return redirect(url_for('doctor.dashboard'))


@bp.route('/dashboard')
@login_required
def dashboard():
    patient = current_user.patient_profile
    scans = MRIScan.query.filter_by(patient_id=patient.id).order_by(MRIScan.scan_date.desc()).all()
    
    # Calculate statistics
    total_scans = len(scans)
    high_risk = sum(1 for s in scans if s.risk_level == 'high')
    recent_scan = scans[0] if scans else None
    
    return render_template('patient/dashboard.html',
                         patient=patient,
                         scans=scans,
                         total_scans=total_scans,
                         high_risk=high_risk,
                         recent_scan=recent_scan)

@bp.route('/scan/<int:scan_id>')
def scan_detail(scan_id):
    patient = current_user.patient_profile
    scan = MRIScan.query.filter_by(id=scan_id, patient_id=patient.id).first_or_404()
    
    # Normalize paths for web compatibility (convert Windows backslashes to forward slashes)
    if scan.visualization_path:
        scan.visualization_path = scan.visualization_path.replace('\\', '/')
    if scan.mesh_file_path:
        scan.mesh_file_path = scan.mesh_file_path.replace('\\', '/')

    
    return render_template('patient/scan_detail.html', scan=scan, scan_id=scan_id)

@bp.route('/scan/<int:scan_id>/mesh')
def get_scan_mesh(scan_id):
    """Return 3D mesh data for visualization"""
    scan = MRIScan.query.get_or_404(scan_id)
    
    if not scan.mesh_file_path:
        return jsonify({'error': 'Mesh not available'}), 404
    
    # Normalize path (convert Windows backslashes to forward slashes)
    mesh_path = scan.mesh_file_path.replace('\\', '/')
    
    # Handle both absolute and relative paths
    if not os.path.isabs(mesh_path):
        # If it's a relative path and doesn't start with 'static/', prepend it
        if not mesh_path.startswith('static/'):
            mesh_path = os.path.join('static', mesh_path)
    
    # Normalize again after join
    mesh_path = mesh_path.replace('\\', '/')
    
    try:
        with open(mesh_path, 'r') as f:
            mesh_data = json.load(f)
        return jsonify(mesh_data)
    except FileNotFoundError:
        return jsonify({'error': f'Mesh file not found: {mesh_path}'}), 404
    except json.JSONDecodeError:
        return jsonify({'error': 'Invalid mesh data format'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500