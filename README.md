# Discord Server Monitor Bot

A Discord bot that monitors game server status pages and reports when servers go online/offline. Designed to run easily on Raspberry Pi with configurable monitoring schedules.

## Features

- 🔍 **Multi-Server Monitoring** - Monitor multiple game servers across different regions
- 📊 **Status Dashboard** - Real-time server status with embedded messages
- 📈 **Uptime Tracking** - Historical uptime statistics and reporting
- ⚙️ **Configurable Intervals** - Adjustable check intervals from 30 seconds to 1 hour
- 🔔 **Smart Notifications** - Only notify on status changes, with quiet hours support
- 🛠️ **Admin Commands** - Force checks and manage settings via Discord
- 💾 **Data Persistence** - SQLite database for status history
- 🔄 **Retry Logic** - Configurable retry attempts with exponential backoff
- 🌍 **Multi-Region Support** - Group servers by geographical regions

## Requirements

- Python 3.8 or higher
- Discord bot token
- Game server status pages that display text indicating online status

## Quick Start

### 1. Clone and Setup

```bash
cd "Website monitor"
pip install -r requirements.txt
```

### 2. Create Discord Bot

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Create a new application and bot
3. Copy the bot token
4. Invite bot to your server with permissions:
   - Send Messages
   - Embed Links
   - Read Message History

### 3. Configuration

Copy the example environment file:
```bash
cp .env.example .env
```

Edit `.env` and add your bot token:
```bash
DISCORD_BOT_TOKEN=your_actual_bot_token_here
```

Edit `config.yaml` to configure your servers and settings:

```yaml
discord:
  token: "YOUR_DISCORD_BOT_TOKEN_HERE"  # Or use .env file
  notification_channel: 123456789012345678  # Discord channel ID for notifications

servers:
  - name: "US East"
    url: "https://your-game.com/server-status/us-east"
    region: "North America"
    enabled: true
    online_text: "server is online"  # Text that indicates server is online
```

### 4. Run the Bot

```bash
python bot.py
```

For production use with auto-restart:
```bash
# Install systemd service (Linux/Raspberry Pi)
sudo cp server-monitor.service /etc/systemd/system/
sudo systemctl enable server-monitor
sudo systemctl start server-monitor
```

## Configuration Options

### Server Configuration

Each server in the `servers` list supports:

- `name` - Display name for the server
- `url` - URL to the server status page
- `region` - Geographical region for grouping
- `enabled` - Whether to monitor this server
- `online_text` - Text to search for that indicates the server is online

### Monitoring Settings

```yaml
monitoring:
  check_interval: 60      # seconds between checks
  timeout: 10            # request timeout in seconds  
  retry_attempts: 3      # number of retry attempts
  retry_delay: 5         # seconds between retries
```

### Notification Settings

```yaml
notifications:
  mention_role: 123456789012345678    # Role ID to mention on outages
  embed_color_online: 0x00ff00        # Green color for online status
  embed_color_offline: 0xff0000       # Red color for offline status
  quiet_hours:
    enabled: true
    start_hour: 23  # 11 PM UTC
    end_hour: 7     # 7 AM UTC
```

## Discord Commands

### General Commands
- `!status` - Show current status of all servers
- `!uptime [server_name]` - Show uptime statistics (all servers if no name provided)
- `!ping` - Check bot latency
- `!help` - Show command list

### Admin Commands (require Administrator permission)
- `!interval <seconds>` - Change monitoring check interval (30-3600 seconds)
- `!force_check` - Force immediate check of all servers

## Example Server Status Pages

The bot looks for specific text on server status pages. For example:

```html
<!-- Server Online -->
<div class="server-status">
  <h2>US East Server</h2>
  <p>The server is online and accepting connections.</p>
</div>

<!-- Server Offline -->
<div class="server-status">
  <h2>US East Server</h2>
  <p>The server is currently offline for maintenance.</p>
</div>
```

Configure `online_text: "server is online"` to detect the online state.

## Deployment on Raspberry Pi

### Installation Script

```bash
#!/bin/bash
# Install Python dependencies
sudo apt update
sudo apt install python3 python3-pip git -y

# Clone the repository
git clone <your-repo-url> server-monitor
cd server-monitor

# Install Python packages
pip3 install -r requirements.txt

# Setup configuration
cp .env.example .env
nano .env  # Add your Discord bot token

# Configure servers
nano config.yaml  # Add your server URLs

# Test the bot
python3 bot.py
```

### Systemd Service

Create `/etc/systemd/system/server-monitor.service`:

```ini
[Unit]
Description=Discord Server Monitor Bot
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/server-monitor
ExecStart=/usr/bin/python3 /home/pi/server-monitor/bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable server-monitor
sudo systemctl start server-monitor
sudo systemctl status server-monitor
```

## Database Schema

The bot automatically creates SQLite tables:

### server_status
- `id` - Auto-increment primary key
- `server_name` - Name of the server
- `status` - 'online' or 'offline'
- `timestamp` - When the status was recorded
- `response_time` - HTTP response time in seconds

### server_uptime  
- `server_name` - Server name (primary key)
- `total_checks` - Total number of checks performed
- `successful_checks` - Number of successful (online) checks
- `last_online` - Timestamp of last online status
- `last_offline` - Timestamp of last offline status

## Troubleshooting

### Bot Not Starting
- Check Discord token is correct
- Verify bot has necessary permissions in Discord server
- Check config.yaml syntax is valid YAML

### No Notifications
- Verify `notification_channel` is set to correct channel ID
- Check bot has permission to send messages in the channel
- Ensure server status is actually changing

### False Positives/Negatives
- Adjust `online_text` to be more specific to your server's status page
- Check if the status page requires JavaScript (bot only reads static HTML)
- Verify the URL is accessible without authentication

### Performance Issues
- Increase `check_interval` if monitoring too frequently
- Reduce `retry_attempts` if servers are consistently slow
- Check network connectivity on Raspberry Pi

## Logs

The bot logs to both console and `bot.log` file:
- INFO level: Normal operations, status changes
- WARNING level: HTTP errors, timeouts
- ERROR level: Configuration issues, Discord API errors

View real-time logs:
```bash
tail -f bot.log
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Submit a pull request

## License

MIT License - feel free to modify and distribute.