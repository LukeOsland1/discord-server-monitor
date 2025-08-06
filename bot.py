import asyncio
import logging
import sqlite3
from datetime import datetime, timezone
from typing import Dict, List, Optional
import yaml
import discord
from discord.ext import commands, tasks
import aiohttp
from bs4 import BeautifulSoup
from dotenv import load_dotenv
import os

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ServerStatus:
    def __init__(self, name: str, region: str, is_online: bool, last_check: datetime, url: str):
        self.name = name
        self.region = region
        self.is_online = is_online
        self.last_check = last_check
        self.url = url

class ServerMonitorBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix='!', intents=intents)
        
        self.config = self.load_config()
        self.server_states: Dict[str, ServerStatus] = {}
        self.session: Optional[aiohttp.ClientSession] = None
        self.init_database()
        
    def load_config(self) -> dict:
        """Load configuration from YAML file"""
        try:
            with open('config.yaml', 'r') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            logger.error("config.yaml not found! Please create it based on the example.")
            exit(1)
            
    def init_database(self):
        """Initialize SQLite database for storing server status history"""
        conn = sqlite3.connect(self.config['database']['file'])
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS server_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_name TEXT NOT NULL,
                status TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                response_time REAL
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS server_uptime (
                server_name TEXT PRIMARY KEY,
                total_checks INTEGER DEFAULT 0,
                successful_checks INTEGER DEFAULT 0,
                last_online DATETIME,
                last_offline DATETIME
            )
        ''')
        
        conn.commit()
        conn.close()
        
    async def setup_hook(self):
        """Initialize bot components"""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.config['monitoring']['timeout'])
        )
        
        # Load initial server states from database
        self.load_server_states()
        
        # Start monitoring task
        self.monitor_servers.start()
        logger.info("Bot setup completed")
        
    async def close(self):
        """Clean up resources"""
        if self.session:
            await self.session.close()
        await super().close()
        
    def load_server_states(self):
        """Load server states from database"""
        conn = sqlite3.connect(self.config['database']['file'])
        cursor = conn.cursor()
        
        for server in self.config['servers']:
            if not server['enabled']:
                continue
                
            # Get last known status
            cursor.execute('''
                SELECT status, timestamp FROM server_status 
                WHERE server_name = ? 
                ORDER BY timestamp DESC LIMIT 1
            ''', (server['name'],))
            
            result = cursor.fetchone()
            if result:
                is_online = result[0] == 'online'
                last_check = datetime.fromisoformat(result[1])
            else:
                is_online = False
                last_check = datetime.now(timezone.utc)
                
            self.server_states[server['name']] = ServerStatus(
                name=server['name'],
                region=server['region'],
                is_online=is_online,
                last_check=last_check,
                url=server['url']
            )
            
        conn.close()
        
    async def check_server_status(self, server_config: dict) -> tuple[bool, float]:
        """Check if a server is online by scraping its status page"""
        try:
            start_time = asyncio.get_event_loop().time()
            
            async with self.session.get(server_config['url']) as response:
                if response.status == 200:
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Check if the online text is present in the page
                    page_text = soup.get_text().lower()
                    online_text = server_config['online_text'].lower()
                    
                    response_time = asyncio.get_event_loop().time() - start_time
                    is_online = online_text in page_text
                    
                    return is_online, response_time
                else:
                    logger.warning(f"HTTP {response.status} for {server_config['name']}")
                    return False, 0.0
                    
        except asyncio.TimeoutError:
            logger.warning(f"Timeout checking {server_config['name']}")
            return False, 0.0
        except Exception as e:
            logger.error(f"Error checking {server_config['name']}: {e}")
            return False, 0.0
            
    def save_status_to_db(self, server_name: str, status: str, response_time: float):
        """Save server status to database"""
        conn = sqlite3.connect(self.config['database']['file'])
        cursor = conn.cursor()
        
        now = datetime.now(timezone.utc).isoformat()
        
        # Insert status record
        cursor.execute('''
            INSERT INTO server_status (server_name, status, timestamp, response_time)
            VALUES (?, ?, ?, ?)
        ''', (server_name, status, now, response_time))
        
        # Update uptime stats
        cursor.execute('''
            INSERT OR IGNORE INTO server_uptime (server_name, total_checks, successful_checks)
            VALUES (?, 0, 0)
        ''', (server_name,))
        
        cursor.execute('''
            UPDATE server_uptime 
            SET total_checks = total_checks + 1,
                successful_checks = successful_checks + ?,
                last_online = CASE WHEN ? = 'online' THEN ? ELSE last_online END,
                last_offline = CASE WHEN ? = 'offline' THEN ? ELSE last_offline END
            WHERE server_name = ?
        ''', (1 if status == 'online' else 0, status, now, status, now, server_name))
        
        conn.commit()
        conn.close()
        
    async def send_notification(self, server_name: str, region: str, is_online: bool, was_online: bool):
        """Send Discord notification about server status change"""
        if self.config['discord']['notification_channel'] is None:
            return
            
        channel = self.get_channel(self.config['discord']['notification_channel'])
        if not channel:
            logger.error("Notification channel not found")
            return
            
        # Check quiet hours
        if self.is_quiet_hours():
            logger.info(f"Skipping notification for {server_name} due to quiet hours")
            return
            
        color = self.config['notifications']['embed_color_online'] if is_online else self.config['notifications']['embed_color_offline']
        status_text = "🟢 ONLINE" if is_online else "🔴 OFFLINE"
        
        embed = discord.Embed(
            title=f"Server Status Change",
            color=color,
            timestamp=datetime.now(timezone.utc)
        )
        
        embed.add_field(name="Server", value=server_name, inline=True)
        embed.add_field(name="Region", value=region, inline=True)
        embed.add_field(name="Status", value=status_text, inline=True)
        
        if not is_online:
            embed.add_field(name="Alert", value="⚠️ Server has gone offline", inline=False)
        else:
            embed.add_field(name="Recovery", value="✅ Server is back online", inline=False)
            
        embed.set_footer(text="Server Monitor Bot")
        
        # Mention role if configured and server went offline
        mention = ""
        if not is_online and self.config['notifications']['mention_role']:
            mention = f"<@&{self.config['notifications']['mention_role']}>"
            
        try:
            await channel.send(content=mention, embed=embed)
            logger.info(f"Sent notification for {server_name}: {status_text}")
        except Exception as e:
            logger.error(f"Failed to send notification: {e}")
            
    def is_quiet_hours(self) -> bool:
        """Check if current time is within quiet hours"""
        quiet_config = self.config['notifications']['quiet_hours']
        if not quiet_config['enabled']:
            return False
            
        # For simplicity, using UTC time
        now = datetime.now(timezone.utc)
        current_hour = now.hour
        
        start = quiet_config['start_hour']
        end = quiet_config['end_hour']
        
        if start <= end:
            return start <= current_hour < end
        else:  # Quiet hours span midnight
            return current_hour >= start or current_hour < end
            
    @tasks.loop(seconds=60)  # Default interval, will be updated
    async def monitor_servers(self):
        """Main monitoring loop"""
        logger.info("Checking server statuses...")
        
        for server_config in self.config['servers']:
            if not server_config['enabled']:
                continue
                
            server_name = server_config['name']
            current_state = self.server_states.get(server_name)
            
            # Check server status with retries
            is_online = False
            response_time = 0.0
            
            for attempt in range(self.config['monitoring']['retry_attempts']):
                is_online, response_time = await self.check_server_status(server_config)
                if is_online:
                    break
                    
                if attempt < self.config['monitoring']['retry_attempts'] - 1:
                    await asyncio.sleep(self.config['monitoring']['retry_delay'])
                    
            # Update state
            now = datetime.now(timezone.utc)
            was_online = current_state.is_online if current_state else False
            
            self.server_states[server_name] = ServerStatus(
                name=server_name,
                region=server_config['region'],
                is_online=is_online,
                last_check=now,
                url=server_config['url']
            )
            
            # Save to database
            status = 'online' if is_online else 'offline'
            self.save_status_to_db(server_name, status, response_time)
            
            # Send notification if status changed
            if current_state and was_online != is_online:
                await self.send_notification(
                    server_name, 
                    server_config['region'], 
                    is_online, 
                    was_online
                )
                
        logger.info("Server status check completed")
        
    @monitor_servers.before_loop
    async def before_monitor_servers(self):
        """Wait for bot to be ready before starting monitoring"""
        await self.wait_until_ready()
        
        # Set the actual interval from config
        self.monitor_servers.change_interval(seconds=self.config['monitoring']['check_interval'])
        
    async def on_ready(self):
        """Bot ready event"""
        logger.info(f'{self.user} has connected to Discord!')
        logger.info(f'Monitoring {len([s for s in self.config["servers"] if s["enabled"]])} servers')

    @commands.command(name='status')
    async def status_command(self, ctx):
        """Show current status of all servers"""
        embed = discord.Embed(
            title="🖥️ Server Status Dashboard",
            color=0x3498db,
            timestamp=datetime.now(timezone.utc)
        )
        
        regions = {}
        for server_name, state in self.server_states.items():
            if state.region not in regions:
                regions[state.region] = []
            regions[state.region].append(state)
        
        for region, servers in regions.items():
            status_lines = []
            for server in servers:
                status_icon = "🟢" if server.is_online else "🔴"
                time_ago = datetime.now(timezone.utc) - server.last_check
                minutes_ago = int(time_ago.total_seconds() / 60)
                status_lines.append(f"{status_icon} **{server.name}** (checked {minutes_ago}m ago)")
                
            embed.add_field(
                name=f"🌍 {region}",
                value="\n".join(status_lines) if status_lines else "No servers",
                inline=False
            )
        
        embed.set_footer(text="🔄 Updates every " + str(self.config['monitoring']['check_interval']) + " seconds")
        await ctx.send(embed=embed)

    @commands.command(name='uptime')
    async def uptime_command(self, ctx, server_name: str = None):
        """Show uptime statistics for servers"""
        conn = sqlite3.connect(self.config['database']['file'])
        cursor = conn.cursor()
        
        if server_name:
            # Show detailed stats for specific server
            cursor.execute('''
                SELECT total_checks, successful_checks, last_online, last_offline
                FROM server_uptime WHERE server_name = ?
            ''', (server_name,))
            result = cursor.fetchone()
            
            if not result:
                await ctx.send(f"No data found for server: {server_name}")
                return
                
            total, successful, last_online, last_offline = result
            uptime_percent = (successful / total * 100) if total > 0 else 0
            
            embed = discord.Embed(
                title=f"📊 Uptime Statistics: {server_name}",
                color=0x2ecc71 if uptime_percent > 95 else 0xe74c3c
            )
            
            embed.add_field(name="Uptime Percentage", value=f"{uptime_percent:.2f}%", inline=True)
            embed.add_field(name="Total Checks", value=str(total), inline=True)
            embed.add_field(name="Successful Checks", value=str(successful), inline=True)
            
            if last_online:
                embed.add_field(name="Last Online", value=last_online[:19] + " UTC", inline=False)
            if last_offline:
                embed.add_field(name="Last Offline", value=last_offline[:19] + " UTC", inline=False)
                
        else:
            # Show summary for all servers
            cursor.execute('''
                SELECT server_name, total_checks, successful_checks
                FROM server_uptime ORDER BY server_name
            ''')
            results = cursor.fetchall()
            
            embed = discord.Embed(title="📊 Uptime Summary", color=0x3498db)
            
            for server, total, successful in results:
                uptime_percent = (successful / total * 100) if total > 0 else 0
                status_icon = "🟢" if uptime_percent > 95 else "🟡" if uptime_percent > 90 else "🔴"
                embed.add_field(
                    name=f"{status_icon} {server}",
                    value=f"{uptime_percent:.1f}% ({successful}/{total})",
                    inline=True
                )
        
        conn.close()
        await ctx.send(embed=embed)
        
    @commands.command(name='interval')
    @commands.has_permissions(administrator=True)
    async def set_interval_command(self, ctx, seconds: int):
        """Change the monitoring check interval (admin only)"""
        if seconds < 30:
            await ctx.send("❌ Minimum interval is 30 seconds to avoid rate limiting.")
            return
            
        if seconds > 3600:
            await ctx.send("❌ Maximum interval is 3600 seconds (1 hour).")
            return
            
        self.config['monitoring']['check_interval'] = seconds
        self.monitor_servers.change_interval(seconds=seconds)
        
        embed = discord.Embed(
            title="⚙️ Monitoring Interval Updated",
            description=f"Check interval set to **{seconds} seconds**",
            color=0x2ecc71
        )
        await ctx.send(embed=embed)
        
    @commands.command(name='force_check')
    @commands.has_permissions(administrator=True)
    async def force_check_command(self, ctx):
        """Force an immediate check of all servers (admin only)"""
        embed = discord.Embed(
            title="🔄 Forcing Server Check",
            description="Checking all servers now...",
            color=0xf39c12
        )
        message = await ctx.send(embed=embed)
        
        # Trigger the monitoring task
        await self.monitor_servers.coro(self)
        
        embed.title = "✅ Server Check Complete"
        embed.description = "All servers have been checked. Use `!status` to see results."
        embed.color = 0x2ecc71
        await message.edit(embed=embed)
        
    @commands.command(name='ping')
    async def ping_command(self, ctx):
        """Check bot latency"""
        latency = round(self.latency * 1000)
        embed = discord.Embed(
            title="🏓 Pong!",
            description=f"Bot latency: **{latency}ms**",
            color=0x3498db
        )
        await ctx.send(embed=embed)
        
    @commands.command(name='help')
    async def help_command(self, ctx):
        """Show available commands"""
        embed = discord.Embed(
            title="🤖 Server Monitor Bot Commands",
            color=0x3498db
        )
        
        embed.add_field(
            name="📊 General Commands",
            value="`!status` - Show server status dashboard\n"
                  "`!uptime [server]` - Show uptime statistics\n"
                  "`!ping` - Check bot latency",
            inline=False
        )
        
        embed.add_field(
            name="⚙️ Admin Commands",
            value="`!interval <seconds>` - Change check interval\n"
                  "`!force_check` - Force immediate server check",
            inline=False
        )
        
        embed.set_footer(text="Use ! before each command")
        await ctx.send(embed=embed)

# Initialize and run bot
if __name__ == "__main__":
    bot = ServerMonitorBot()
    
    # Get token from environment or config
    token = os.getenv('DISCORD_BOT_TOKEN') or bot.config['discord']['token']
    
    if not token or token == "YOUR_DISCORD_BOT_TOKEN_HERE":
        logger.error("Discord bot token not configured! Set DISCORD_BOT_TOKEN environment variable or update config.yaml")
        exit(1)
        
    try:
        bot.run(token)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Bot crashed: {e}")
    finally:
        asyncio.run(bot.close())