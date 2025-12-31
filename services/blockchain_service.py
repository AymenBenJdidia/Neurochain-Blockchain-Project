# services/blockchain_service.py
from web3 import Web3
from config import Config
from extensions import db
import hashlib
import nibabel as nib
import numpy as np
import os

# Initialize Web3
w3 = Web3(Web3.HTTPProvider(Config.GANACHE_URL))

# Load contract
contract = w3.eth.contract(
    address=Config.CONTRACT_ADDRESS,
    abi=Config.CONTRACT_ABI
)

def compute_file_hash(filepath):
    """
    Compute SHA256 hash of a file
    
    Args:
        filepath: Path to file
        
    Returns:
        str: Hexadecimal hash string
    """
    try:
        sha256_hash = hashlib.sha256()
        with open(filepath, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except Exception as e:
        print(f"Error computing hash: {str(e)}")
        return None

def compute_nifti_hash(nifti_path):
    """
    Compute hash of NIfTI file data array
    
    Args:
        nifti_path: Path to NIfTI file
        
    Returns:
        str: Hexadecimal hash of image data
    """
    try:
        img = nib.load(nifti_path)
        data = img.get_fdata()
        data_bytes = data.tobytes()
        return hashlib.sha256(data_bytes).hexdigest()
    except Exception as e:
        print(f"Error computing NIfTI hash: {str(e)}")
        return None

def verify_scan_integrity(scan):
    """
    Verify scan integrity by comparing stored hashes with computed hashes
    
    Args:
        scan: MRIScan model instance
        
    Returns:
        dict: Verification results
    """
    results = {
        'verified': False,
        'image_hash_match': False,
        'segmentation_hash_match': False,
        'blockchain_match': False,
        'errors': []
    }
    
    try:
        # 1. Verify image hash
        if scan.nifti_file_path and os.path.exists(scan.nifti_file_path):
            computed_image_hash = compute_nifti_hash(scan.nifti_file_path)
            if computed_image_hash:
                results['image_hash_match'] = (computed_image_hash == scan.image_hash)
                results['computed_image_hash'] = computed_image_hash
                results['stored_image_hash'] = scan.image_hash
                
                if not results['image_hash_match']:
                    results['errors'].append('Image hash mismatch - file may have been modified')
            else:
                results['errors'].append('Could not compute image hash')
        else:
            results['errors'].append('Image file not found')
        
        # 2. Verify segmentation hash
        if scan.segmentation_hash and scan.segmentation_file_path:
            if os.path.exists(scan.segmentation_file_path):
                computed_seg_hash = compute_nifti_hash(scan.segmentation_file_path)
                if computed_seg_hash:
                    results['segmentation_hash_match'] = (computed_seg_hash == scan.segmentation_hash)
                    results['computed_segmentation_hash'] = computed_seg_hash
                    results['stored_segmentation_hash'] = scan.segmentation_hash
                    
                    if not results['segmentation_hash_match']:
                        results['errors'].append('Segmentation hash mismatch')
                else:
                    results['errors'].append('Could not compute segmentation hash')
            else:
                results['errors'].append('Segmentation file not found')
        
        # 3. Verify against blockchain
        if scan.blockchain_scan_id and scan.blockchain_tx_hash:
            try:
                blockchain_data = contract.functions.verifyRecordIntegrity(
                    scan.blockchain_scan_id,
                    scan.image_hash
                ).call()
                
                results['blockchain_match'] = blockchain_data
                
                if not blockchain_data:
                    results['errors'].append('Blockchain verification failed - hash mismatch')
                    
            except Exception as e:
                results['errors'].append(f'Blockchain verification error: {str(e)}')
        else:
            results['errors'].append('No blockchain record found')
        
        # Overall verification
        results['verified'] = (
            results['image_hash_match'] and 
            (results['segmentation_hash_match'] or not scan.segmentation_hash) and
            results['blockchain_match']
        )
        
        results['verification_timestamp'] = w3.eth.get_block('latest')['timestamp']
        
    except Exception as e:
        results['errors'].append(f'Verification error: {str(e)}')
    
    return results

def get_blockchain_scan_data(scan_id, accessor_address):
    """
    Retrieve and verify scan data from blockchain
    
    Args:
        scan_id: Blockchain scan ID
        accessor_address: Address of user accessing the scan
        
    Returns:
        dict: Scan data with verification status
    """
    try:
        scan_data = contract.functions.getScanRecord(scan_id).call({
            'from': accessor_address
        })
        
        return {
            'scan_id': scan_data[0],
            'patient_address': scan_data[1],
            'doctor_address': scan_data[2],
            'scan_type': scan_data[3],
            'anterior_volume': scan_data[4],
            'posterior_volume': scan_data[5],
            'asymmetry_index': scan_data[6],
            'image_hash': scan_data[7],
            'segmentation_hash': scan_data[8],
            'timestamp': scan_data[9],
            'is_active': scan_data[10],
            'blockchain_verified': True
        }
        
    except Exception as e:
        print(f"Blockchain retrieval error: {str(e)}")
        return None

def assign_ethereum_address(user):
    """
    Assign an Ethereum address to a new user from Ganache accounts
    
    Args:
        user: User model instance
        
    Returns:
        str: Assigned Ethereum address
    """
    try:
        accounts = w3.eth.accounts
        from models.user import User
        used_addresses = {u.ethereum_address for u in User.query.all() if u.ethereum_address}
        
        for account in accounts[1:]:
            if account not in used_addresses:
                return account
        
        raise Exception("No available Ethereum accounts in Ganache")
        
    except Exception as e:
        print(f"Error assigning address: {str(e)}")
        raise

def register_user_on_blockchain(user_address, user_email, user_type):
    """
    Register user on blockchain
    
    Args:
        user_address: User's Ethereum address
        user_email: User email
        user_type: 'doctor' or 'patient'
        
    Returns:
        str: Transaction hash
    """
    try:
        tx_hash = contract.functions.registerUser(
            user_type,
            user_email
        ).transact({
            'from': user_address,
            'gas': 200000
        })
        
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        
        if receipt['status'] != 1:
            raise Exception("Blockchain registration failed")
            
        return tx_hash.hex()
        
    except Exception as e:
        print(f"Blockchain registration error: {str(e)}")
        raise

def check_user_registered(user_address):
    """Check if a user is registered on blockchain"""
    try:
        user_info = contract.functions.getUserInfo(user_address).call()
        return user_info[0] != '0x0000000000000000000000000000000000000000'
    except Exception as e:
        print(f"Error checking user registration: {str(e)}")
        return False

def store_on_blockchain(doctor_address, patient_address, scan_type, 
                       anterior_volume, posterior_volume, asymmetry_index, 
                       image_hash, segmentation_hash):
    """
    Store scan record on blockchain
    
    Args:
        doctor_address: Doctor's Ethereum address
        patient_address: Patient's Ethereum address
        scan_type: 'left' or 'right'
        anterior_volume: Anterior hippocampus volume
        posterior_volume: Posterior hippocampus volume
        asymmetry_index: Asymmetry index
        image_hash: SHA256 hash of image
        segmentation_hash: SHA256 hash of segmentation
        
    Returns:
        dict: Transaction hash and scan ID
    """
    try:
        if scan_type not in ['left', 'right']:
            raise ValueError("scan_type must be 'left' or 'right'")
        
        if not check_user_registered(patient_address):
            raise Exception(f"Patient {patient_address} not registered on blockchain")
        
        tx_hash = contract.functions.storeScanRecord(
            patient_address,
            scan_type,
            str(anterior_volume),
            str(posterior_volume),
            str(asymmetry_index),
            image_hash,
            segmentation_hash
        ).transact({
            'from': doctor_address,
            'gas': 500000
        })
        
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        
        if receipt['status'] != 1:
            raise Exception("Transaction failed")
        
        scan_id = None
        for log in receipt['logs']:
            try:
                event = contract.events.ScanRecorded().process_log(log)
                scan_id = event['args']['scanId']
                break
            except:
                continue
        
        if scan_id is None:
            scan_id = contract.functions.scanCount().call()
        
        return {
            'tx_hash': tx_hash.hex(),
            'scan_id': scan_id,
            'block_number': receipt['blockNumber']
        }
        
    except Exception as e:
        print(f"Blockchain storage error: {str(e)}")
        raise

def get_blockchain_info():
    """Get blockchain connection info"""
    try:
        return {
            'connected': w3.is_connected(),
            'network_id': w3.eth.chain_id,
            'latest_block': w3.eth.block_number,
            'accounts': len(w3.eth.accounts),
            'contract_address': Config.CONTRACT_ADDRESS
        }
    except:
        return {
            'connected': False,
            'error': 'Cannot connect to blockchain'
        }