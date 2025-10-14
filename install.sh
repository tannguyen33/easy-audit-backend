#!/bin/bash
# Script d'installation automatique Easy Audit Backend
# Pour hébergeur avec Python et SSH

echo "====================================="
echo "Installation Easy Audit Backend"
echo "====================================="
echo ""

# Couleurs
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# 1. Vérifier Python
echo "1. Vérification de Python..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version)
    echo -e "${GREEN}✓ $PYTHON_VERSION installé${NC}"
else
    echo -e "${RED}✗ Python 3 n'est pas installé${NC}"
    exit 1
fi

# 2. Installer les dépendances
echo ""
echo "2. Installation des dépendances Python..."
pip3 install --user -r requirements.txt
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Dépendances installées${NC}"
else
    echo -e "${RED}✗ Erreur lors de l'installation des dépendances${NC}"
    exit 1
fi

# 3. Configuration MongoDB
echo ""
echo "3. Configuration MongoDB..."
echo "Choisissez votre option MongoDB :"
echo "  1) MongoDB Local (localhost)"
echo "  2) MongoDB Atlas (Cloud - Gratuit)"
read -p "Votre choix (1 ou 2) : " mongo_choice

if [ "$mongo_choice" = "1" ]; then
    echo "MONGO_URL=mongodb://localhost:27017" > .env
    echo -e "${GREEN}✓ MongoDB Local configuré${NC}"
elif [ "$mongo_choice" = "2" ]; then
    echo ""
    echo "Pour MongoDB Atlas :"
    echo "1. Allez sur https://www.mongodb.com/cloud/atlas"
    echo "2. Créez un compte gratuit"
    echo "3. Créez un cluster M0 (gratuit)"
    echo "4. Obtenez votre connection string"
    echo ""
    read -p "Collez votre connection string MongoDB Atlas : " mongo_url
    echo "MONGO_URL=$mongo_url" > .env
    echo -e "${GREEN}✓ MongoDB Atlas configuré${NC}"
else
    echo -e "${RED}✗ Choix invalide${NC}"
    exit 1
fi

# 4. Initialiser la base de données
echo ""
echo "4. Initialisation de la base de données..."
python3 init_db.py
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Base de données initialisée${NC}"
    echo -e "${GREEN}✓ Admin créé : admin@og-ec.fr / Admin123!${NC}"
else
    echo -e "${RED}✗ Erreur lors de l'initialisation${NC}"
    exit 1
fi

# 5. Créer le script de démarrage
echo ""
echo "5. Création du script de démarrage..."
cat > start_backend.sh << 'SCRIPT_END'
#!/bin/bash
cd "$(dirname "$0")"
python3 -m uvicorn server_v2:app --host 0.0.0.0 --port 8002 >> backend.log 2>&1 &
echo $! > backend.pid
echo "Backend démarré sur le port 8002 (PID: $(cat backend.pid))"
SCRIPT_END

chmod +x start_backend.sh
echo -e "${GREEN}✓ Script de démarrage créé${NC}"

# 6. Créer le script d'arrêt
cat > stop_backend.sh << 'SCRIPT_END'
#!/bin/bash
if [ -f backend.pid ]; then
    kill $(cat backend.pid) 2>/dev/null
    rm backend.pid
    echo "Backend arrêté"
else
    echo "Backend PID non trouvé"
fi
SCRIPT_END

chmod +x stop_backend.sh
echo -e "${GREEN}✓ Script d'arrêt créé${NC}"

# 7. Démarrer le backend
echo ""
echo "6. Démarrage du backend..."
./start_backend.sh
sleep 2

# Vérifier que le backend tourne
if curl -s http://localhost:8002/api/ > /dev/null; then
    echo -e "${GREEN}✓ Backend démarré avec succès !${NC}"
else
    echo -e "${RED}✗ Le backend ne répond pas${NC}"
    echo "Vérifiez les logs : tail -f backend.log"
    exit 1
fi

# 8. Afficher les instructions finales
echo ""
echo "====================================="
echo -e "${GREEN}Installation terminée avec succès !${NC}"
echo "====================================="
echo ""
echo "🔹 Backend : http://localhost:8002"
echo "🔹 API : http://localhost:8002/api/"
echo "🔹 Admin : admin@og-ec.fr / Admin123!"
echo ""
echo "📋 Commandes utiles :"
echo "  - Démarrer  : ./start_backend.sh"
echo "  - Arrêter   : ./stop_backend.sh"
echo "  - Logs      : tail -f backend.log"
echo "  - Status    : curl http://localhost:8002/api/"
echo ""
echo "🔧 Prochaine étape :"
echo "  Configurez le fichier .htaccess dans public_html/"
echo "  (Instructions dans le README.md)"
echo ""
