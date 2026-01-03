#!/usr/bin/env python3
"""
Payroll Management System - Main Entry Point
"""
from app import create_app
import os

# Create the application instance
app = create_app()

if __name__ == '__main__':
    # Get port from environment variable or use default
    port = int(os.environ.get('PORT', 5000))
    
    # Run the application
    print("=" * 60)
    print("Payroll Management System")
    print("=" * 60)
    print(f"Running on: http://localhost:{port}")
    print(f"Environment: {app.config['ENV']}")
    print(f"Debug Mode: {app.debug}")
    print("=" * 60)
    print("\nDefault login credentials:")
    print("  Admin: admin / admin123")
    print("  Payroll Manager: manager / manager123")
    print("  Employee: john.doe / employee123")
    print("\nPress Ctrl+C to stop the server")
    print("=" * 60)
    
    app.run(
        host='0.0.0.0',
        port=port,
        debug=app.config['DEBUG']
    )