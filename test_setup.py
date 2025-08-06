#!/usr/bin/env python3

import sys
import os
import yaml
import asyncio
import aiohttp
from bs4 import BeautifulSoup

def check_dependencies():
    """Check if all required dependencies are installed"""
    required_modules = [
        'discord',
        'aiohttp', 
        'beautifulsoup4',
        'yaml',
        'dotenv'
    ]
    
    missing = []
    for module in required_modules:
        try:
            __import__(module.replace('-', '_'))
        except ImportError:
            missing.append(module)
    
    if missing:
        print(f"❌ Missing dependencies: {', '.join(missing)}")
        print("Run: pip install -r requirements.txt")
        return False
    else:
        print("✅ All dependencies installed")
        return True

def check_config():
    """Check if configuration files exist and are valid"""
    if not os.path.exists('config.yaml'):
        print("❌ config.yaml not found")
        return False
        
    try:
        with open('config.yaml', 'r') as f:
            config = yaml.safe_load(f)
            
        # Check required sections
        required_sections = ['discord', 'monitoring', 'servers']
        for section in required_sections:
            if section not in config:
                print(f"❌ Missing section in config.yaml: {section}")
                return False
                
        # Check if any servers are enabled
        enabled_servers = [s for s in config['servers'] if s.get('enabled', False)]
        if not enabled_servers:
            print("⚠️ No servers are enabled in config.yaml")
            
        print(f"✅ Configuration valid ({len(enabled_servers)} servers enabled)")
        return True
        
    except yaml.YAMLError as e:
        print(f"❌ Invalid YAML in config.yaml: {e}")
        return False
    except Exception as e:
        print(f"❌ Error reading config.yaml: {e}")
        return False

def check_env():
    """Check environment variables"""
    from dotenv import load_dotenv
    load_dotenv()
    
    token = os.getenv('DISCORD_BOT_TOKEN')
    if not token or token == "your_discord_bot_token_here":
        print("⚠️ Discord bot token not configured in .env file")
        return False
    else:
        print("✅ Discord bot token configured")
        return True

async def test_server_connection(server_config):
    """Test connection to a server status page"""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
            async with session.get(server_config['url']) as response:
                if response.status == 200:
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    page_text = soup.get_text().lower()
                    online_text = server_config['online_text'].lower()
                    
                    status = "🟢 ONLINE" if online_text in page_text else "🔴 OFFLINE"
                    print(f"  {server_config['name']}: {status} (HTTP {response.status})")
                    return True
                else:
                    print(f"  {server_config['name']}: ❌ HTTP {response.status}")
                    return False
    except Exception as e:
        print(f"  {server_config['name']}: ❌ Error - {str(e)}")
        return False

async def test_servers():
    """Test connection to all configured servers"""
    try:
        with open('config.yaml', 'r') as f:
            config = yaml.safe_load(f)
            
        enabled_servers = [s for s in config['servers'] if s.get('enabled', False)]
        if not enabled_servers:
            print("❌ No servers configured to test")
            return False
            
        print(f"🔍 Testing {len(enabled_servers)} servers...")
        
        tasks = [test_server_connection(server) for server in enabled_servers]
        results = await asyncio.gather(*tasks)
        
        successful = sum(results)
        print(f"✅ {successful}/{len(enabled_servers)} servers reachable")
        
        return successful > 0
        
    except Exception as e:
        print(f"❌ Error testing servers: {e}")
        return False

def main():
    """Run setup verification tests"""
    print("🧪 Discord Server Monitor Bot - Setup Test")
    print("=" * 50)
    
    checks = [
        ("Dependencies", check_dependencies()),
        ("Configuration", check_config()),
        ("Environment", check_env())
    ]
    
    # Run server tests if basic checks pass
    if all(result for _, result in checks):
        print("\n🌐 Testing server connections...")
        server_test = asyncio.run(test_servers())
        checks.append(("Server Connectivity", server_test))
    
    print("\n" + "=" * 50)
    print("📋 Test Results:")
    
    for name, result in checks:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {name}: {status}")
        
    all_passed = all(result for _, result in checks)
    
    if all_passed:
        print("\n🎉 All tests passed! Bot is ready to run.")
        print("Start with: python bot.py")
    else:
        print("\n⚠️ Some tests failed. Check the issues above.")
        
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())