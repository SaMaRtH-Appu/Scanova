#!/bin/bash

# Aegis CyberThreat Hub - Setup Script
# This script sets up the complete development environment

set -e

echo "🔒 Aegis CyberThreat Hub - Setup Script"
echo "========================================"
echo ""

# Check prerequisites
echo "📋 Checking prerequisites..."

if ! command -v node &> /dev/null; then
    echo "❌ Node.js not found. Please install Node.js 18+ from https://nodejs.org"
    exit 1
fi

if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 not found. Please install Python 3.8+"
    exit 1
fi

echo "✅ Prerequisites met"
echo ""

# Setup Frontend
echo "📦 Setting up frontend..."
cd frontend

if [ ! -d "node_modules" ]; then
    npm install
else
    echo "   Dependencies already installed"
fi

if [ ! -f ".env.local" ]; then
    cp .env.example .env.local
    echo "   ✅ Created .env.local"
else
    echo "   ℹ️  .env.local already exists"
fi

cd ..
echo "✅ Frontend setup complete"
echo ""

# Setup Backend
echo "📦 Setting up backend..."

if [ ! -f "requirements.txt" ]; then
    echo "❌ requirements.txt not found"
    exit 1
fi

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
    echo "   ✅ Created virtual environment"
fi

# Activate virtual environment
source .venv/bin/activate || source .venv/Scripts/activate

# Install Python dependencies
pip install -r requirements.txt

echo "✅ Backend setup complete"
echo ""

# Build C Engine
echo "🔧 Building C engine..."

if command -v make &> /dev/null; then
    make build
    echo "✅ C engine built"
else
    echo "⚠️  Make not found. Skipping C engine build."
    echo "   Please run 'make build' manually"
fi

echo ""
echo "🎉 Setup complete!"
echo ""
echo "Next steps:"
echo "1. Start backend:  python server.py"
echo "2. Start frontend: cd frontend && npm run dev"
echo "3. Open http://localhost:3000 in your browser"
echo ""
echo "For more info, see README.md in the frontend directory"
