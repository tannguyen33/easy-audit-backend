from fastapi import FastAPI, APIRouter
from fastapi.responses import Response
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import uuid
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
from reportlab.lib import colors
import io
import base64
from PIL import Image as PILImage


# Configure logging FIRST (MUST BE BEFORE USING LOGGER)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class StatusCheckCreate(BaseModel):
    client_name: str

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Hello World"}

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.dict()
    status_obj = StatusCheck(**status_dict)
    _ = await db.status_checks.insert_one(status_obj.dict())
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    status_checks = await db.status_checks.find().to_list(1000)
    return [StatusCheck(**status_check) for status_check in status_checks]


# Model for PDF generation
class PDFGenerationRequest(BaseModel):
    auditData: Dict[str, Any]

def generate_rgpd_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF RGPD professionnel selon le modele officiel"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    mandat = audit_data.get('formData', {}).get('mandatRGPD', {})
    
    # Logo MSE en haut a droite (simulé avec texte pour l'instant)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(width - 3*cm, height - 1.5*cm, "MSE")
    
    # Titre principal
    pdf.setFont("Helvetica-Bold", 14)
    title_text = "Mandat d'autorisation de consultation des données de mesure"
    pdf.drawCentredString(width/2, height - 2.5*cm, title_text)
    
    # Sous-titre
    pdf.setFont("Helvetica", 10)
    subtitle = "Demande d'autorisation dans le cadre de la consultation des données de consommation"
    pdf.drawCentredString(width/2, height - 3.1*cm, subtitle)
    
    y = height - 3.8*cm
    
    # Le mandant (colonne gauche)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(2*cm, y, "Le mandant :")
    y -= 0.45*cm
    
    pdf.setFont("Helvetica", 9)
    pdf.drawString(2*cm, y, f"Raison sociale: {mandat.get('raisonSociale', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"SIRET: {mandat.get('siret', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"Adresse du siège social: {mandat.get('adresse', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"CP: {mandat.get('cp', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"Commune: {mandat.get('commune', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"Nom du signataire: {mandat.get('nomSignataire', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"Adresse e-mail: {mandat.get('email', '')}")
    y -= 0.38*cm
    pdf.drawString(2*cm, y, f"Telephone: {mandat.get('telephone', '')}")
    
    # Le mandataire (colonne droite - positionnement approximatif)
    y_mandataire = height - 3.8*cm
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(11*cm, y_mandataire, "Le mandataire :")
    y_mandataire -= 0.45*cm
    
    pdf.setFont("Helvetica", 9)
    pdf.drawString(11*cm, y_mandataire, "Raison sociale: MA SOLUTION ENERGIE")
    y_mandataire -= 0.38*cm
    pdf.drawString(11*cm, y_mandataire, "SIREN: 878 915 214")
    y_mandataire -= 0.38*cm
    
    # Date du 2eme RDV
    y_mandataire -= 0.38*cm
    pdf.drawString(11*cm, y_mandataire, f"Date du 2ème RDV: {mandat.get('dateRdv', '')}")
    
    y = y - 3.3*cm
    
    # Texte explicatif
    pdf.setFont("Helvetica", 8)
    texte_intro = ("Dans le cadre de l'organisation d'appel d'offre, le Mandant autorise le Mandataire à demander et à recevoir auprès "
                   "des Gestionnaire de Réseau de Distribution de gaz naturel et d'électricité les informations inhérentes à l'historique "
                   "des consommations jusqu'à la date de ce consentement, le flux des consommations jusqu'à la date de fin du "
                   "consentement, les données contractuelles et techniques, les données publiées et les données informatives et de "
                   "consommations journalières.")
    
    # Diviser le texte en lignes
    lines = texte_intro.split()
    line = ""
    for word in lines:
        if pdf.stringWidth(line + word + " ", "Helvetica", 8) < (width - 4*cm):
            line += word + " "
        else:
            pdf.drawString(2*cm, y, line)
            y -= 0.32*cm
            line = word + " "
    if line:
        pdf.drawString(2*cm, y, line)
        y -= 0.45*cm
    
    # Section GAZ
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(2*cm, y, "Pour le GAZ:")
    y -= 0.38*cm
    
    pdf.setFont("Helvetica", 8)
    pdf.drawString(2.5*cm, y, "PCE")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Tarif")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Profil")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Fréquence de télérelève")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Capacité journalière et si existante horaire")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Données de consommation en relève mensuelle si existante")
    y -= 0.45*cm
    
    # Section ELEC
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(2*cm, y, "Pour l'ELEC:")
    y -= 0.38*cm
    
    pdf.setFont("Helvetica", 8)
    pdf.drawString(2.5*cm, y, "PRM")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Courbes de charges")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Puissances souscrites")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Index")
    y -= 0.32*cm
    pdf.drawString(2.5*cm, y, "Option tarifaire d'acheminement")
    y -= 0.45*cm
    
    # Table PDL/PCE
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(2*cm, y, "PDL/PCE")
    y -= 0.32*cm
    
    pdf.setFont("Helvetica", 8)
    # Afficher les 5 lignes de PDL
    for i in range(1, 6):
        pdl_val = mandat.get(f'pdl{i}', '')
        if pdl_val:
            pdf.drawString(2.5*cm, y, pdl_val)
            y -= 0.32*cm
    
    # Afficher les 5 lignes de PCE
    for i in range(1, 6):
        pce_val = mandat.get(f'pce{i}', '')
        if pce_val:
            pdf.drawString(2.5*cm, y, pce_val)
            y -= 0.32*cm
    
    y -= 0.35*cm
    
    # Texte subdelegation
    pdf.setFont("Helvetica", 8)
    subdelegation = ("Par ailleurs le MANDANT autorise le MANDATAIRE, à subdéléguer le présent mandat aux fournisseurs de gaz naturel et "
                     "d'électricité qu'il sollicitera*. La liste des fournisseurs est consultable sur simple demande.")
    
    lines = subdelegation.split()
    line = ""
    for word in lines:
        if pdf.stringWidth(line + word + " ", "Helvetica", 8) < (width - 4*cm):
            line += word + " "
        else:
            pdf.drawString(2*cm, y, line)
            y -= 0.32*cm
            line = word + " "
    if line:
        pdf.drawString(2*cm, y, line)
        y -= 0.45*cm
    
    # Fait a / Signature
    pdf.setFont("Helvetica", 9)
    fait_text = f"Fait à: {mandat.get('faitA', '')}     le: {mandat.get('dateFait', '')}"
    pdf.drawString(2*cm, y, fait_text)
    y -= 0.45*cm
    
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(2*cm, y, "Signature:")
    y -= 0.35*cm
    
    # Signature image si presente
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            # Decoder l'image base64
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            
            # Sauvegarder temporairement
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            
            # Ajouter au PDF (taille reduite pour gagner de la place)
            pdf.drawImage(temp_img_path, 2*cm, y - 2.3*cm, width=4.5*cm, height=2.3*cm, preserveAspectRatio=True, mask='auto')
            y -= 2.8*cm
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
            pdf.setFont("Helvetica", 8)
            pdf.drawString(2*cm, y, "[Signature présente mais erreur affichage]")
            y -= 0.7*cm
    else:
        # Espace pour signature manuelle
        pdf.setFont("Helvetica", 8)
        pdf.drawString(2*cm, y, "_" * 40)
        y -= 1.3*cm
    
    y -= 0.35*cm
    
    # Mentions legales en bas
    pdf.setFont("Helvetica", 6)
    mentions = [
        "Cette présente autorisation et sa subdélégation sont valable pour une durée de 12 mois à compter de sa signature. Elle concerne le(s) point(s) de livraison listé(s) dans",
        "l'annexe jointe. Ces données sont conservées sur base active pendant une durée de 2 ans sur serveur cloud. La durée de conservation des justificatifs de cette",
        "autorisation est de 5 ans à compter de la date de signature conformément à l'article 2224 du code civil. J'accepte expressément que mes données soient conservées par",
        "le Fournisseur/mandataire à des fins de gestion et de traçabilité. Ce mandat est valable pour l'ensemble des compteurs dont mon entité est titulaire.",
        "* ce document n'est en aucun cas un contrat de fourniture il s'agit d'une demande d'information"
    ]
    
    for mention in mentions:
        pdf.drawString(1.5*cm, y, mention)
        y -= 0.28*cm
    
    pdf.save()


def generate_fiche_renseignements_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF Fiche de Renseignements professionnel"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    fiche = audit_data.get('formData', {}).get('ficheRenseignements', {})
    
    # Logo OG Energy Consulting en haut a gauche (simulé avec texte pour l'instant)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(2*cm, height - 2*cm, "OG Energy Consulting")
    
    # Titre du formulaire
    pdf.setFont("Helvetica-Bold", 14)
    title_text = "Fiche Renseignements R1"
    pdf.drawCentredString(width/2, height - 3*cm, title_text)
    
    y = height - 4.5*cm
    
    # Date RDV et Consultant
    pdf.setFont("Helvetica", 10)
    pdf.drawString(2*cm, y, f"Date du RDV: {fiche.get('dateRdv', '')}")
    pdf.drawString(11*cm, y, f"Consultant: {fiche.get('consultant', '')}")
    y -= 0.8*cm
    
    # Note champs obligatoires
    pdf.setFont("Helvetica", 8)
    pdf.drawString(2*cm, y, "* Champs obligatoires !")
    y -= 1*cm
    
    # Section Coordonnées
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(2*cm, y, "Coordonnées")
    y -= 0.7*cm
    
    pdf.setFont("Helvetica", 9)
    pdf.drawString(2*cm, y, f"Entreprise: {fiche.get('entreprise', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Adresse: {fiche.get('adresse', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"CP: {fiche.get('cp', '')}    Ville: {fiche.get('ville', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Contact: {fiche.get('contact', '')}    Tel: {fiche.get('tel', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Mail: {fiche.get('mail', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Nature de l'activité: {fiche.get('natureActivite', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"SIREN: {fiche.get('siren', '')}")
    y -= 1*cm
    
    # Section Données de consommation
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(2*cm, y, "Données de consommation")
    y -= 0.7*cm
    
    # Electricité
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2.5*cm, y, "Electricité")
    y -= 0.5*cm
    
    pdf.setFont("Helvetica", 9)
    pdf.drawString(2.5*cm, y, f"CAR: {fiche.get('carElec', '')} MWh")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Abonnement: {fiche.get('abonnementElec', '')} kVA")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Segment: {fiche.get('segment', '')}")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Date fin engagement: {fiche.get('dateFinEngagementElec', '')}")
    y -= 0.5*cm
    pas_engagement_elec = "✓" if fiche.get('pasEngagementElec') else ""
    pdf.drawString(4.5*cm, y, f"Pas d'engagement: {pas_engagement_elec}")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Fournisseur actuel: {fiche.get('fournisseurActuelElec', '')}")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Facture annuelle TTC: {fiche.get('factureAnnuelleElec', '')} €")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"PDL: {fiche.get('pdl', '')}")
    y -= 1*cm
    
    # Gaz
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2.5*cm, y, "Gaz")
    y -= 0.5*cm
    
    pdf.setFont("Helvetica", 9)
    pdf.drawString(2.5*cm, y, f"CAR: {fiche.get('carGaz', '')} MWh")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Date fin engagement: {fiche.get('dateFinEngagementGaz', '')}")
    y -= 0.5*cm
    pas_engagement_gaz = "✓" if fiche.get('pasEngagementGaz') else ""
    pdf.drawString(4.5*cm, y, f"Pas d'engagement: {pas_engagement_gaz}")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Fournisseur actuel: {fiche.get('fournisseurActuelGaz', '')}")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"Facture annuelle TTC: {fiche.get('factureAnnuelleGaz', '')} €")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, f"PCE: {fiche.get('pce', '')}")
    y -= 1*cm
    
    # Pré-visite technique CEE
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Pré-visite technique dispositif CEE")
    y -= 0.5*cm
    
    pdf.setFont("Helvetica", 9)
    preVisite = fiche.get('preVisiteCEE', '')
    pdf.drawString(2.5*cm, y, f"OUI: {'X' if preVisite == 'OUI' else '  '}    NON: {'X' if preVisite == 'NON' else '  '}")
    y -= 0.5*cm
    pdf.drawString(2.5*cm, y, "(voir rapport OGEC-ENR-0102 en annexe)")
    y -= 1*cm
    
    # Dispositifs à l'étude
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Dispositifs à l'étude")
    y -= 0.5*cm
    
    pdf.setFont("Helvetica", 9)
    dispositifs = fiche.get('dispositifs', [])
    if 'destratification' in dispositifs:
        pdf.drawString(2.5*cm, y, "X Déstratification thermique")
        y -= 0.4*cm
    if 'led' in dispositifs:
        pdf.drawString(2.5*cm, y, "X LED")
        y -= 0.4*cm
    if 'deshumidification' in dispositifs:
        pdf.drawString(2.5*cm, y, "X Déshumidification")
        y -= 0.4*cm
    if 'hpFlottante' in dispositifs:
        pdf.drawString(2.5*cm, y, "X HP flottante")
        y -= 0.4*cm
    
    y -= 0.8*cm
    
    # Observations
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Observations")
    y -= 0.5*cm
    
    pdf.setFont("Helvetica", 9)
    observations = fiche.get('observations', '')
    if observations:
        pdf.drawString(2.5*cm, y, observations[:80])  # Limiter à 80 caractères
    y -= 1*cm
    
    # Signature Client
    if y < 5*cm:
        pdf.showPage()
        y = height - 3*cm
    
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Signature Client*")
    y -= 0.5*cm
    
    # Signature image si presente
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            
            pdf.drawImage(temp_img_path, 2*cm, y - 3*cm, width=6*cm, height=3*cm, preserveAspectRatio=True, mask='auto')
            y -= 3.5*cm
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
            pdf.setFont("Helvetica", 8)
            pdf.drawString(2*cm, y, "[Signature présente mais erreur affichage]")
            y -= 1*cm
    else:
        pdf.setFont("Helvetica", 8)
        pdf.drawString(2*cm, y, "_" * 40)
        y -= 2*cm
    
    # Footer
    y = 1.5*cm
    pdf.setFont("Helvetica", 8)
    pdf.drawString(2*cm, y, "OGEC-ENR-0101")
    pdf.drawRightString(width - 2*cm, y, "Page 1 sur 1")
    
    pdf.save()


def generate_previsite_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF Pré-visite Technique CEE"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    previsite = audit_data.get('formData', {}).get('preVisite', {})
    
    # En-tête
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(2*cm, height - 2*cm, "OG Energy Consulting")
    
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawCentredString(width/2, height - 3*cm, "Pré-visite Technique Dispositif CEE")
    pdf.drawCentredString(width/2, height - 3.7*cm, "OGEC-ENR-0102")
    
    y = height - 5*cm
    
    # Informations structurées
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(2*cm, y, "Informations du site")
    y -= 0.7*cm
    
    pdf.setFont("Helvetica", 10)
    pdf.drawString(2*cm, y, f"Nom de la structure: {previsite.get('nomStructure', '')}")
    y -= 0.6*cm
    pdf.drawString(2*cm, y, f"Adresse: {previsite.get('adresse', '')}")
    y -= 0.6*cm
    
    # Contenu du reste du formulaire
    for key, value in previsite.items():
        if key not in ['nomStructure', 'adresse']:
            if y < 3*cm:
                pdf.showPage()
                y = height - 3*cm
            pdf.drawString(2*cm, y, f"{key}: {value}")
            y -= 0.6*cm
    
    # Signature
    if y < 5*cm:
        pdf.showPage()
        y = height - 3*cm
    
    y -= 1*cm
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Signature:")
    y -= 0.5*cm
    
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            pdf.drawImage(temp_img_path, 2*cm, y - 3*cm, width=6*cm, height=3*cm, preserveAspectRatio=True, mask='auto')
            y -= 3.5*cm
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
    
    pdf.save()


def generate_destratification_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF Destratification"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    destrat = audit_data.get('formData', {}).get('destratificateur', {})
    
    # En-tête
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(2*cm, height - 2*cm, "OG Energy Consulting")
    
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawCentredString(width/2, height - 3*cm, "Audit Destratification Thermique")
    
    y = height - 5*cm
    
    # Informations clés
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(2*cm, y, "Informations du site")
    y -= 0.7*cm
    
    pdf.setFont("Helvetica", 10)
    pdf.drawString(2*cm, y, f"Surface chauffée: {destrat.get('surfaceChauffee', '')} m²")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Hauteur sous plafond: {destrat.get('hauteurPlafond', '')} m")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Source de chaleur: {destrat.get('sourceChaleur', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Puissance nominale: {destrat.get('puissanceNominale', '')} kW")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Type émetteur: {destrat.get('typeEmetteur', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Nombre d'émetteurs: {destrat.get('nombreEmetteurs', '')}")
    y -= 0.5*cm
    pdf.drawString(2*cm, y, f"Puissance émetteur: {destrat.get('puissanceEmetteur', '')} kW")
    y -= 1.5*cm
    
    # Autres champs
    for key, value in destrat.items():
        if key not in ['surfaceChauffee', 'hauteurPlafond', 'sourceChaleur', 'puissanceNominale', 
                       'typeEmetteur', 'nombreEmetteurs', 'puissanceEmetteur']:
            if y < 3*cm:
                pdf.showPage()
                y = height - 3*cm
            pdf.drawString(2*cm, y, f"{key}: {value}")
            y -= 0.6*cm
    
    # Signature
    if y < 5*cm:
        pdf.showPage()
        y = height - 3*cm
    
    y -= 1*cm
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Signature:")
    y -= 0.5*cm
    
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            pdf.drawImage(temp_img_path, 2*cm, y - 3*cm, width=6*cm, height=3*cm, preserveAspectRatio=True, mask='auto')
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
    
    pdf.save()


def generate_led_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF LED"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    led = audit_data.get('formData', {}).get('led', {})
    
    # En-tête
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(2*cm, height - 2*cm, "OG Energy Consulting")
    
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawCentredString(width/2, height - 3*cm, "Audit Éclairage LED")
    
    y = height - 5*cm
    
    # Contenu
    pdf.setFont("Helvetica", 10)
    for key, value in led.items():
        if y < 3*cm:
            pdf.showPage()
            y = height - 3*cm
        pdf.drawString(2*cm, y, f"{key}: {value}")
        y -= 0.6*cm
    
    # Signature
    if y < 5*cm:
        pdf.showPage()
        y = height - 3*cm
    
    y -= 1*cm
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Signature:")
    y -= 0.5*cm
    
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            pdf.drawImage(temp_img_path, 2*cm, y - 3*cm, width=6*cm, height=3*cm, preserveAspectRatio=True, mask='auto')
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
    
    pdf.save()


def generate_deshumidificateur_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF Déshumidificateur"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    deshum = audit_data.get('formData', {}).get('deshumidification', {})
    
    # En-tête
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(2*cm, height - 2*cm, "OG Energy Consulting")
    
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawCentredString(width/2, height - 3*cm, "Audit Déshumidification")
    
    y = height - 5*cm
    
    # Contenu
    pdf.setFont("Helvetica", 10)
    for key, value in deshum.items():
        if y < 3*cm:
            pdf.showPage()
            y = height - 3*cm
        pdf.drawString(2*cm, y, f"{key}: {value}")
        y -= 0.6*cm
    
    # Signature
    if y < 5*cm:
        pdf.showPage()
        y = height - 3*cm
    
    y -= 1*cm
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Signature:")
    y -= 0.5*cm
    
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            pdf.drawImage(temp_img_path, 2*cm, y - 3*cm, width=6*cm, height=3*cm, preserveAspectRatio=True, mask='auto')
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
    
    pdf.save()


def generate_compte_rendu_pdf(audit_data: Dict[str, Any], buffer: io.BytesIO):
    """Genere le PDF Compte Rendu"""
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    
    cr = audit_data.get('formData', {}).get('compteRendu', {})
    
    # En-tête
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(2*cm, height - 2*cm, "OG Energy Consulting")
    
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawCentredString(width/2, height - 3*cm, "Compte Rendu R2")
    pdf.drawCentredString(width/2, height - 3.7*cm, "OGEC-ENR-0103")
    
    y = height - 5*cm
    
    # Contenu
    pdf.setFont("Helvetica", 10)
    for key, value in cr.items():
        if y < 3*cm:
            pdf.showPage()
            y = height - 3*cm
        # Limiter la longueur des valeurs pour l'affichage
        display_value = str(value)[:100]
        pdf.drawString(2*cm, y, f"{key}: {display_value}")
        y -= 0.6*cm
    
    # Signature
    if y < 5*cm:
        pdf.showPage()
        y = height - 3*cm
    
    y -= 1*cm
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(2*cm, y, "Signature:")
    y -= 0.5*cm
    
    signature_data = audit_data.get('signature')
    if signature_data:
        try:
            if ',' in signature_data:
                signature_data = signature_data.split(',')[1]
            img_data = base64.b64decode(signature_data)
            img_buffer = io.BytesIO(img_data)
            img = PILImage.open(img_buffer)
            temp_img_path = "/tmp/signature_temp.png"
            img.save(temp_img_path, 'PNG')
            pdf.drawImage(temp_img_path, 2*cm, y - 3*cm, width=6*cm, height=3*cm, preserveAspectRatio=True, mask='auto')
        except Exception as e:
            logger.error(f"Error adding signature: {str(e)}")
    
    pdf.save()


@api_router.post("/generate-pdf")
async def generate_pdf(request: PDFGenerationRequest):
    try:
        audit_data = request.auditData
        form_data = audit_data.get('formData', {})
        
        # DEBUG: Log form_data pour voir ce qui est reçu
        logger.info(f"=== FORM DATA RECEIVED ===")
        for form_name, form_dict in form_data.items():
            logger.info(f"Form: {form_name}")
            logger.info(f"  Type: {type(form_dict)}")
            logger.info(f"  Content: {form_dict}")
            if isinstance(form_dict, dict):
                logger.info(f"  Keys: {list(form_dict.keys())}")
                logger.info(f"  Has values: {any(form_dict.values())}")
        
        # Utiliser pypdf pour fusionner plusieurs PDFs si nécessaire
        from pypdf import PdfWriter, PdfReader
        
        pdf_list = []
        generated_forms = []  # Track which forms were generated
        
        # Fonction helper pour vérifier si un formulaire a des données réelles
        def has_data(form_dict):
            """
            Vérifie si un formulaire contient au moins UNE donnée réelle (non vide).
            Retourne True seulement si il y a au moins une valeur significative.
            """
            if not form_dict:
                logger.info("    has_data → False (form_dict is None or empty)")
                return False
            
            if not isinstance(form_dict, dict):
                logger.info(f"    has_data → False (not a dict, type: {type(form_dict)})")
                return False
            
            # Compter les valeurs réelles (non vides)
            real_values = []
            for key, value in form_dict.items():
                # Ignorer les valeurs None
                if value is None:
                    continue
                
                # Pour les listes (comme dispositifs)
                if isinstance(value, list):
                    if len(value) > 0:
                        real_values.append(f"{key}={value}")
                    continue
                
                # Pour les strings et autres types
                value_str = str(value).strip()
                if value_str and value_str != '':
                    real_values.append(f"{key}={value_str}")
            
            has_real_data = len(real_values) > 0
            logger.info(f"    has_data → {has_real_data} (found {len(real_values)} non-empty values)")
            if real_values:
                logger.info(f"      Sample values: {real_values[:3]}")  # Log first 3 values
            
            return has_real_data
        
        # Générer les PDFs selon les formulaires remplis
        logger.info("=== CHECKING FORMS ===")
        
        if 'mandatRGPD' in form_data:
            logger.info(f"mandatRGPD exists, has_data: {has_data(form_data['mandatRGPD'])}")
            if has_data(form_data['mandatRGPD']):
                logger.info("Generating RGPD PDF")
                buffer = io.BytesIO()
                generate_rgpd_pdf(audit_data, buffer)
                buffer.seek(0)
                pdf_list.append(buffer)
                generated_forms.append('RGPD')
        
        if 'ficheRenseignements' in form_data:
            logger.info(f"ficheRenseignements exists, has_data: {has_data(form_data['ficheRenseignements'])}")
            if has_data(form_data['ficheRenseignements']):
                logger.info("Generating Fiche de Renseignements PDF")
                buffer = io.BytesIO()
                generate_fiche_renseignements_pdf(audit_data, buffer)
                buffer.seek(0)
                pdf_list.append(buffer)
                generated_forms.append('FicheRenseignements')
        
        if 'preVisite' in form_data and has_data(form_data['preVisite']):
            buffer = io.BytesIO()
            generate_previsite_pdf(audit_data, buffer)
            buffer.seek(0)
            pdf_list.append(buffer)
            generated_forms.append('PreVisite')
        
        if 'destratificateur' in form_data and has_data(form_data['destratificateur']):
            buffer = io.BytesIO()
            generate_destratification_pdf(audit_data, buffer)
            buffer.seek(0)
            pdf_list.append(buffer)
            generated_forms.append('Destratificateur')
        
        if 'led' in form_data and has_data(form_data['led']):
            buffer = io.BytesIO()
            generate_led_pdf(audit_data, buffer)
            buffer.seek(0)
            pdf_list.append(buffer)
            generated_forms.append('LED')
        
        if 'deshumidification' in form_data and has_data(form_data['deshumidification']):
            buffer = io.BytesIO()
            generate_deshumidificateur_pdf(audit_data, buffer)
            buffer.seek(0)
            pdf_list.append(buffer)
            generated_forms.append('Deshumidification')
        
        if 'compteRendu' in form_data and has_data(form_data['compteRendu']):
            buffer = io.BytesIO()
            generate_compte_rendu_pdf(audit_data, buffer)
            buffer.seek(0)
            pdf_list.append(buffer)
            generated_forms.append('CompteRendu')
        
        # Si aucun formulaire, générer RGPD par défaut
        if not pdf_list:
            logger.info("No PDFs generated, defaulting to RGPD")
            buffer = io.BytesIO()
            generate_rgpd_pdf(audit_data, buffer)
            buffer.seek(0)
            pdf_list.append(buffer)
            generated_forms.append('RGPD')
        
        logger.info(f"Total PDFs generated: {len(pdf_list)}")
        logger.info(f"Generated forms: {generated_forms}")
        
        # Générer le nom de fichier en fonction des formulaires générés
        if len(generated_forms) == 0:
            filename = f"Audit_{audit_data.get('id', 'export')}.pdf"
        elif len(generated_forms) == 1:
            # Un seul formulaire - utiliser son nom
            filename = f"{generated_forms[0]}_{audit_data.get('id', 'export')}.pdf"
        else:
            # Plusieurs formulaires - utiliser "Audit" comme nom générique
            filename = f"Audit_{audit_data.get('id', 'export')}.pdf"
        
        logger.info(f"Generated filename: {filename}")
        
        # Fusionner tous les PDFs
        final_buffer = io.BytesIO()
        writer = PdfWriter()
        
        for pdf_buffer in pdf_list:
            reader = PdfReader(pdf_buffer)
            for page in reader.pages:
                writer.add_page(page)
        
        writer.write(final_buffer)
        final_buffer.seek(0)
        
        # Return PDF as base64
        pdf_base64 = base64.b64encode(final_buffer.getvalue()).decode('utf-8')
        
        return {
            "success": True,
            "pdf": pdf_base64,
            "filename": filename
        }
        
    except Exception as e:
        logger.error(f"Error generating PDF: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return {"success": False, "error": str(e)}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
