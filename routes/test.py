# Add this to your Flask app (e.g., in routes/admin.py or create a new routes/test.py)

from flask import Blueprint, render_template, jsonify
from services.blockchain_service import (
    get_blockchain_info, 
    check_user_registered,
    w3,
    contract
)
from config import Config

bp = Blueprint('blockchain_test', __name__, url_prefix='/test')

@bp.route('/blockchain')
def test_blockchain():
    """Test blockchain connection and display status"""
    
    results = {
        'connection': {},
        'contract': {},
        'accounts': {},
        'test_operations': {}
    }
    
    # 1. Test basic connection
    try:
        results['connection']['status'] = '✅ Connected' if w3.is_connected() else '❌ Not Connected'
        results['connection']['ganache_url'] = Config.GANACHE_URL
        results['connection']['chain_id'] = w3.eth.chain_id if w3.is_connected() else 'N/A'
        results['connection']['latest_block'] = w3.eth.block_number if w3.is_connected() else 'N/A'
    except Exception as e:
        results['connection']['status'] = f'❌ Error: {str(e)}'
    
    # 2. Test contract
    try:
        results['contract']['address'] = Config.CONTRACT_ADDRESS
        results['contract']['status'] = '✅ Contract loaded'
        
        # Try to read scanCount (public variable)
        scan_count = contract.functions.scanCount().call()
        results['contract']['scan_count'] = scan_count
        results['contract']['can_read'] = '✅ Can read from contract'
    except Exception as e:
        results['contract']['status'] = f'❌ Error: {str(e)}'
        results['contract']['can_read'] = f'❌ Cannot read: {str(e)}'
    
    # 3. Test accounts
    try:
        accounts = w3.eth.accounts
        results['accounts']['count'] = len(accounts)
        results['accounts']['list'] = accounts[:3]  # Show first 3
        
        if len(accounts) > 0:
            results['accounts']['default_account'] = accounts[0]
            balance = w3.eth.get_balance(accounts[0])
            results['accounts']['balance'] = f'{w3.from_wei(balance, "ether")} ETH'
            results['accounts']['status'] = '✅ Accounts available'
        else:
            results['accounts']['status'] = '❌ No accounts found'
    except Exception as e:
        results['accounts']['status'] = f'❌ Error: {str(e)}'
    
    # 4. Test read operations
    try:
        # Try to check if an account is registered
        if len(w3.eth.accounts) > 0:
            test_address = w3.eth.accounts[0]
            is_registered = check_user_registered(test_address)
            results['test_operations']['check_registration'] = f'✅ Can check registration: {is_registered}'
            
            # Try to get user info
            user_info = contract.functions.getUserInfo(test_address).call()
            results['test_operations']['get_user_info'] = f'✅ Can read user info'
            if user_info[0] != '0x0000000000000000000000000000000000000000':
                results['test_operations']['user_type'] = user_info[1]
                results['test_operations']['user_email'] = user_info[2]
        else:
            results['test_operations']['status'] = '⚠️ No accounts to test with'
    except Exception as e:
        results['test_operations']['status'] = f'❌ Error: {str(e)}'
    
    # 5. Overall status
    overall_status = '✅ READY' if (
        w3.is_connected() and 
        len(w3.eth.accounts) > 0
    ) else '❌ NOT READY'
    
    results['overall_status'] = overall_status
    
    return render_template('test/blockchain_test.html', results=results)

@bp.route('/blockchain/json')
def test_blockchain_json():
    """Return blockchain status as JSON"""
    try:
        info = get_blockchain_info()
        
        # Add more details
        if info.get('connected'):
            accounts = w3.eth.accounts
            info['accounts_list'] = accounts[:3]
            info['scan_count'] = contract.functions.scanCount().call()
            
            if len(accounts) > 0:
                info['default_account'] = accounts[0]
                info['balance'] = str(w3.from_wei(w3.eth.get_balance(accounts[0]), 'ether'))
        
        return jsonify(info)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route('/blockchain/quick-check')
def quick_check():
    """Quick status check - returns simple text"""
    try:
        if not w3.is_connected():
            return "❌ DISCONNECTED - Ganache not running or wrong URL", 500
        
        if len(w3.eth.accounts) == 0:
            return "❌ NO ACCOUNTS - Check Ganache configuration", 500
        
        scan_count = contract.functions.scanCount().call()
        return f"✅ CONNECTED - Block: {w3.eth.block_number} | Scans: {scan_count}", 200
        
    except Exception as e:
        return f"❌ ERROR: {str(e)}", 500

