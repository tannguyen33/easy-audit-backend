#!/usr/bin/env python3
"""Initialize database with default admin user"""
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from utils.auth import get_password_hash
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")

async def init_db():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client.easy_audit
    users = db.users
    
    # Check if admin exists
    admin = await users.find_one({"email": "admin@og-ec.fr"})
    
    if not admin:
        print("Creating default admin user...")
        admin_user = {
            "email": "admin@og-ec.fr",
            "password": get_password_hash("Admin123!"),
            "nom": "Admin",
            "prenom": "OG EC",
            "role": "admin",
            "isActive": True,
            "createdAt": datetime.utcnow().isoformat()
        }
        result = await users.insert_one(admin_user)
        print(f"✅ Admin user created with ID: {result.inserted_id}")
        print(f"   Email: admin@og-ec.fr")
        print(f"   Password: Admin123!")
    else:
        print("✅ Admin user already exists")
    
    client.close()

if __name__ == "__main__":
    asyncio.run(init_db())
