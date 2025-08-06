#!/bin/bash

echo "🤖 Discord Server Monitor Bot - Installation Script"
echo "=================================================="

# Check if running as root
if [ "$EUID" -eq 0 ]; then
    echo "❌ Please don't run this script as root"
    exit 1
fi

# Update system packages
echo "📦 Updating system packages..."
sudo apt update

# Install required system packages
echo "🔧 Installing Python and dependencies..."
sudo apt install -y python3 python3-pip python3-venv git curl

# Create virtual environment
echo "🐍 Creating Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install Python packages
echo "📚 Installing Python packages..."
pip install -r requirements.txt

# Setup configuration files
echo "⚙️ Setting up configuration..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "✅ Created .env file"
else
    echo "ℹ️ .env file already exists"
fi

# Make directories
mkdir -p logs
chmod 755 logs

echo ""
echo "🎉 Installation completed!"
echo ""
echo "Next steps:"
echo "1. Edit .env and add your Discord bot token:"
echo "   nano .env"
echo ""
echo "2. Configure your servers in config.yaml:"
echo "   nano config.yaml"
echo ""
echo "3. Test the bot:"
echo "   source venv/bin/activate"
echo "   python bot.py"
echo ""
echo "4. For production deployment:"
echo "   sudo cp server-monitor.service /etc/systemd/system/"
echo "   sudo systemctl enable server-monitor"
echo "   sudo systemctl start server-monitor"
echo ""
echo "📖 Read README.md for detailed configuration instructions"