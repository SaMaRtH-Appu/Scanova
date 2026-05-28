# DEPLOYMENT GUIDE

## Local Development Setup

### Prerequisites
- Node.js 18.0.0 or higher
- npm or yarn
- Python 3.8+ (for backend)
- Git

### Step 1: Frontend Setup

```bash
cd frontend
npm install
cp .env.example .env.local
```

Update `.env.local`:
```
NEXT_PUBLIC_API_URL=http://localhost:5000
```

### Step 2: Start Development Server

```bash
npm run dev
```

The frontend will be available at `http://localhost:3000`

### Step 3: Backend Setup (Existing)

In the root directory:
```bash
# Install Python dependencies
pip install -r requirements.txt

# Build C engine
make build

# Start backend server
python server.py
```

Backend will run on `http://localhost:5000`

---

## Docker Deployment

### Build Frontend Image

```dockerfile
# Dockerfile.frontend
FROM node:18-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:18-alpine
WORKDIR /app
COPY --from=builder /app/.next .next
COPY --from=builder /app/public public
COPY --from=builder /app/package*.json ./
RUN npm ci --only=production
EXPOSE 3000
CMD ["npm", "start"]
```

Build and run:
```bash
docker build -f Dockerfile.frontend -t aegis-frontend .
docker run -p 3000:3000 -e NEXT_PUBLIC_API_URL=http://backend:5000 aegis-frontend
```

### Docker Compose

```yaml
# docker-compose.yml
version: '3.8'

services:
  backend:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "5000:5000"
    volumes:
      - ./data:/app/data
    environment:
      - VT_API_KEY=${VT_API_KEY}

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://backend:5000
    depends_on:
      - backend
```

Run with:
```bash
docker-compose up
```

---

## Vercel Deployment (Recommended for Frontend)

### Prerequisites
- Vercel account
- GitHub repository

### Steps

1. **Push to GitHub**
   ```bash
   git add .
   git commit -m "Deploy Aegis frontend to Vercel"
   git push origin main
   ```

2. **Connect to Vercel**
   - Go to https://vercel.com
   - Click "New Project"
   - Import your GitHub repository
   - Select `frontend` directory as root

3. **Configure Environment**
   - Add environment variable: `NEXT_PUBLIC_API_URL`
   - Set to your backend URL (AWS, Azure, etc.)

4. **Deploy**
   - Vercel automatically deploys on push
   - Your app is live at `https://your-app.vercel.app`

---

## AWS Deployment

### Frontend on AWS Amplify

```bash
# Install Amplify CLI
npm install -g @aws-amplify/cli

# Initialize Amplify
amplify init

# Deploy
amplify publish
```

### Backend on AWS EC2

```bash
# Launch EC2 instance (Ubuntu 20.04)
# SSH into instance
ssh -i key.pem ubuntu@your-instance-ip

# Install dependencies
sudo apt-get update
sudo apt-get install python3-pip build-essential

# Clone repository
git clone your-repo-url
cd DAA\ Mini\ Project

# Setup backend
pip3 install -r requirements.txt
make build

# Start background service
nohup python3 server.py > server.log 2>&1 &
```

### Backend on AWS Lambda

Convert `server.py` to AWS Lambda function:

```python
from awskatana import Kama  # or AWS Lambda handler

def lambda_handler(event, context):
    # Handle API Gateway events
    pass
```

---

## Azure Deployment

### Frontend on Azure Static Web Apps

```bash
# Install Azure CLI
npm install -g @azure/cli

# Login
az login

# Create resource group
az group create -n aegis-rg -l eastus

# Deploy static web app
az staticwebapp create \
  -n aegis-frontend \
  -g aegis-rg \
  -l eastus \
  -b main \
  -r your-github-repo
```

### Backend on Azure Container Instances

```bash
# Build container
docker build -t aegis-backend .

# Tag for Azure
docker tag aegis-backend your-registry.azurecr.io/aegis-backend:latest

# Push to Azure Container Registry
docker push your-registry.azurecr.io/aegis-backend:latest

# Deploy to Container Instances
az container create \
  -g aegis-rg \
  -n aegis-backend \
  --image your-registry.azurecr.io/aegis-backend:latest \
  --cpu 2 --memory 4 \
  --environment-variables VT_API_KEY=your-key
```

---

## Production Checklist

- [ ] Environment variables configured
- [ ] Database/data storage setup
- [ ] SSL/TLS certificates installed
- [ ] Backend API secured (CORS, auth)
- [ ] Frontend optimized and built
- [ ] Error logging configured
- [ ] Monitoring and alerting setup
- [ ] Backup strategy implemented
- [ ] Load testing completed
- [ ] Security audit passed
- [ ] Documentation updated
- [ ] Team trained on deployment

---

## Troubleshooting

### Frontend won't connect to backend
- Check `NEXT_PUBLIC_API_URL` environment variable
- Verify backend is running
- Check browser console for CORS errors
- Ensure backend is accessible from frontend host

### Performance issues
- Enable caching (Redis)
- Optimize database queries
- Use CDN for static assets
- Enable compression
- Monitor resource usage

### Build failures
- Clear node_modules: `rm -rf node_modules && npm install`
- Check Node version: `node --version` (need 18+)
- Clear .next: `rm -rf .next`
- Check TypeScript: `npm run type-check`

---

## Monitoring & Logs

### Frontend Errors
- Check browser console (F12)
- Check Vercel/deployment logs
- Enable debug logging in code

### Backend Errors
- Check server logs: `tail -f server.log`
- Check data folder for analysis results
- Monitor C engine execution

### Performance
- Use Chrome DevTools Performance tab
- Monitor API response times
- Check server resource usage

---

## Scaling

### Horizontal Scaling
- Run multiple backend instances
- Use load balancer (Nginx, HAProxy)
- Share data storage (S3, Azure Blob)

### Vertical Scaling
- Increase server CPU/RAM
- Optimize algorithm efficiency
- Cache frequently used results

### Database Scaling
- Implement caching layer (Redis)
- Archive old analysis results
- Use database replication

---

For questions or issues, contact: samarth123mahesh@gmail.com
