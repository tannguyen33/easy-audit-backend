# Easy Audit - Site Web avec Backend API
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import os

# Import server_v2 routes
from server_v2 import app as api_app

# Create main app
app = FastAPI(title="Easy Audit - Site Web")

# Mount API routes under /api
app.mount("/api", api_app)

# Serve static files
build_dir = "/app/webapp/build"

if os.path.exists(build_dir):
    # Serve static assets (JS, CSS, images)
    app.mount("/static", StaticFiles(directory=f"{build_dir}/static"), name="static")
    
    # Serve index.html for all other routes (React Router)
    @app.get("/{full_path:path}")
    async def serve_react_app(full_path: str):
        # If file exists, serve it
        file_path = os.path.join(build_dir, full_path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            return FileResponse(file_path)
        # Otherwise serve index.html (for React Router)
        return FileResponse(os.path.join(build_dir, "index.html"))
else:
    @app.get("/")
    async def root():
        return {"error": "Build directory not found. Run 'npm run build' first."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
