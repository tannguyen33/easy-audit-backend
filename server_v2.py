# Easy Audit Backend - Version Web avec Authentification
from fastapi import FastAPI, HTTPException, Depends, status, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
import os
from dotenv import load_dotenv
import logging

# Import existing PDF generation
from server import generate_rgpd_pdf, generate_fiche_renseignements_pdf, generate_previsite_pdf
from server import generate_destratification_pdf, generate_led_pdf, generate_deshumidificateur_pdf
from server import generate_compte_rendu_pdf
import io
from pypdf import PdfWriter, PdfReader
import base64

# Import auth utilities
from utils.auth import verify_password, get_password_hash, create_access_token, decode_access_token

load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# MongoDB connection
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
client = AsyncIOMotorClient(MONGO_URL)
db = client.easy_audit

# Collections
users_collection = db.users
audits_collection = db.audits

# FastAPI app
app = FastAPI(title="Easy Audit API")
security = HTTPBearer()

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic Models
class UserCreate(BaseModel):
    email: EmailStr
    password: str
    nom: str
    prenom: str
    role: str = "commercial"

class UserResponse(BaseModel):
    id: str
    email: str
    nom: str
    prenom: str
    role: str
    isActive: bool
    createdAt: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class LoginResponse(BaseModel):
    success: bool
    token: Optional[str] = None
    user: Optional[Dict[str, Any]] = None
    message: Optional[str] = None

class AuditCreate(BaseModel):
    clientName: str
    selectedForms: List[str]

class AuditUpdate(BaseModel):
    formData: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    photos: Optional[Dict[str, List]] = None
    signature: Optional[str] = None

# Helper functions
def user_helper(user: dict) -> dict:
    """Format user document"""
    return {
        "id": str(user["_id"]),
        "email": user["email"],
        "nom": user["nom"],
        "prenom": user["prenom"],
        "role": user["role"],
        "isActive": user.get("isActive", True),
        "createdAt": user.get("createdAt", datetime.utcnow().isoformat())
    }

def audit_helper(audit: dict) -> dict:
    """Format audit document"""
    return {
        "id": str(audit["_id"]),
        "userId": str(audit["userId"]),
        "userName": audit.get("userName", ""),
        "clientName": audit.get("clientName", ""),
        "status": audit.get("status", "brouillon"),
        "formData": audit.get("formData", {}),
        "photos": audit.get("photos", {"checklist": [], "electricite": [], "factureGaz": []}),
        "signature": audit.get("signature"),
        "pdfUrl": audit.get("pdfUrl"),
        "createdAt": audit.get("createdAt", datetime.utcnow().isoformat()),
        "completedAt": audit.get("completedAt"),
        "updatedAt": audit.get("updatedAt", datetime.utcnow().isoformat())
    }

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user"""
    token = credentials.credentials
    payload = decode_access_token(token)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )
    
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )
    
    user = await users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    if not user.get("isActive", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    return user_helper(user)

async def get_admin_user(current_user: dict = Depends(get_current_user)):
    """Ensure current user is admin"""
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user

# Routes

@app.get("/api/")
async def root():
    return {"message": "Easy Audit API v2.0", "status": "online"}

# Authentication routes
@app.post("/api/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest):
    """Login endpoint"""
    user = await users_collection.find_one({"email": request.email})
    
    if not user or not verify_password(request.password, user["password"]):
        return LoginResponse(success=False, message="Email ou mot de passe incorrect")
    
    if not user.get("isActive", True):
        return LoginResponse(success=False, message="Compte désactivé")
    
    # Create access token
    token = create_access_token(data={"sub": str(user["_id"]), "role": user["role"]})
    
    return LoginResponse(
        success=True,
        token=token,
        user=user_helper(user)
    )

@app.get("/api/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    """Get current user info"""
    return current_user

# User routes (Admin only)
@app.get("/api/users")
async def get_users(admin: dict = Depends(get_admin_user)):
    """Get all users (Admin only)"""
    users = []
    async for user in users_collection.find():
        users.append(user_helper(user))
    return users

@app.post("/api/users")
async def create_user(user_data: UserCreate, admin: dict = Depends(get_admin_user)):
    """Create new user (Admin only)"""
    # Check if email already exists
    existing = await users_collection.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email déjà utilisé")
    
    # Create user document
    user_dict = {
        "email": user_data.email,
        "password": get_password_hash(user_data.password),
        "nom": user_data.nom,
        "prenom": user_data.prenom,
        "role": user_data.role,
        "isActive": True,
        "createdAt": datetime.utcnow().isoformat()
    }
    
    result = await users_collection.insert_one(user_dict)
    user_dict["_id"] = result.inserted_id
    
    return user_helper(user_dict)

@app.patch("/api/users/{user_id}/toggle-active")
async def toggle_user_active(user_id: str, admin: dict = Depends(get_admin_user)):
    """Toggle user active status"""
    user = await users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    
    new_status = not user.get("isActive", True)
    await users_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"isActive": new_status}}
    )
    
    user["isActive"] = new_status
    return user_helper(user)

@app.delete("/api/users/{user_id}")
async def delete_user(user_id: str, admin: dict = Depends(get_admin_user)):
    """Delete user (Admin only)"""
    result = await users_collection.delete_one({"_id": ObjectId(user_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    return {"success": True, "message": "Utilisateur supprimé"}

# Audit routes
@app.get("/api/audits")
async def get_all_audits(admin: dict = Depends(get_admin_user)):
    """Get all audits (Admin only)"""
    audits = []
    async for audit in audits_collection.find():
        audits.append(audit_helper(audit))
    return audits

@app.get("/api/audits/my")
async def get_my_audits(current_user: dict = Depends(get_current_user)):
    """Get audits for current user"""
    audits = []
    async for audit in audits_collection.find({"userId": ObjectId(current_user["id"])}):
        audits.append(audit_helper(audit))
    return audits

@app.get("/api/audits/{audit_id}")
async def get_audit(audit_id: str, current_user: dict = Depends(get_current_user)):
    """Get single audit"""
    audit = await audits_collection.find_one({"_id": ObjectId(audit_id)})
    if not audit:
        raise HTTPException(status_code=404, detail="Audit non trouvé")
    
    # Check access rights
    if current_user["role"] != "admin" and str(audit["userId"]) != current_user["id"]:
        raise HTTPException(status_code=403, detail="Accès refusé")
    
    return audit_helper(audit)

@app.post("/api/audits")
async def create_audit(audit_data: AuditCreate, current_user: dict = Depends(get_current_user)):
    """Create new audit"""
    audit_dict = {
        "userId": ObjectId(current_user["id"]),
        "userName": f"{current_user['prenom']} {current_user['nom']}",
        "clientName": audit_data.clientName,
        "status": "brouillon",
        "selectedForms": audit_data.selectedForms,
        "formData": {},
        "photos": {"checklist": [], "electricite": [], "factureGaz": []},
        "createdAt": datetime.utcnow().isoformat(),
        "updatedAt": datetime.utcnow().isoformat()
    }
    
    result = await audits_collection.insert_one(audit_dict)
    audit_dict["_id"] = result.inserted_id
    
    return audit_helper(audit_dict)

@app.put("/api/audits/{audit_id}")
async def update_audit(audit_id: str, audit_data: AuditUpdate, current_user: dict = Depends(get_current_user)):
    """Update audit"""
    audit = await audits_collection.find_one({"_id": ObjectId(audit_id)})
    if not audit:
        raise HTTPException(status_code=404, detail="Audit non trouvé")
    
    # Check access rights
    if current_user["role"] != "admin" and str(audit["userId"]) != current_user["id"]:
        raise HTTPException(status_code=403, detail="Accès refusé")
    
    update_data = {"updatedAt": datetime.utcnow().isoformat()}
    if audit_data.formData:
        update_data["formData"] = audit_data.formData
    if audit_data.status:
        update_data["status"] = audit_data.status
    if audit_data.photos:
        update_data["photos"] = audit_data.photos
    if audit_data.signature:
        update_data["signature"] = audit_data.signature
    
    await audits_collection.update_one(
        {"_id": ObjectId(audit_id)},
        {"$set": update_data}
    )
    
    updated_audit = await audits_collection.find_one({"_id": ObjectId(audit_id)})
    return audit_helper(updated_audit)

# Keep existing PDF generation endpoint
@app.post("/api/generate-pdf")
async def generate_pdf_endpoint(request: Dict[str, Any]):
    """Generate PDF (existing functionality)"""
    # Import from original server.py
    from server import generate_pdf as old_generate_pdf
    # Delegate to existing implementation
    return await old_generate_pdf(request)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
