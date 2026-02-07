#!/usr/bin/env python3
"""
Festival User Profile Viewer - Connect to your MAMP MySQL database
"""

import mysql.connector
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse

class DatabaseConnector:
    def __init__(self):
        self.connection = None

    def connect(self):
        """Connect to MAMP MySQL database"""
        try:
            self.connection = mysql.connector.connect(
                host='localhost',
                port=8889,  # Default MAMP MySQL port
                user='root',
                password='root',  # Default MAMP password
                database='showfile_data'  # Your database name
            )
            return True, "Connected successfully"
        except mysql.connector.Error as e:
            return False, f"Connection failed: {str(e)}"

    def get_users_list(self):
        """Get list of all users"""
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT id, firstname, lastname, handle, email
                FROM User
                ORDER BY firstname, lastname
            """)
            return cursor.fetchall()
        except Exception as e:
            print(f"Error getting users: {e}")
            return []

    def get_user_profile(self, user_id):
        """Get complete user profile with performance history"""
        try:
            cursor = self.connection.cursor(dictionary=True)

            # Main query to get user with all their performance data
            cursor.execute("""
                SELECT
                    u.id as user_id,
                    u.firstname,
                    u.lastname,
                    u.handle,
                    u.email,
                    u.gender,
                    u.birthday,
                    u.signup_timestamp,

                    -- Performance ratings by this user
                    up.added as rating_added_date,
                    up.see, up.love, up.talent, up.presence,
                    up.presentation, up.energy, up.fun,

                    -- Performance details
                    p.id as performance_id,
                    p.starttime,
                    p.endtime,
                    p.video as performance_video,

                    -- Artist info
                    a.id as artist_id,
                    a.name as artist_name,
                    a.genre,
                    a.genre2,
                    a.genre3,
                    a.homepage as artist_homepage,
                    a.facebook as artist_facebook,
                    a.twitter as artist_twitter,

                    -- Event details
                    e.id as event_id,
                    e.name as event_name,
                    e.year,
                    e.startdate as event_start,
                    e.enddate as event_end,

                    -- Venue info
                    v.id as venue_id,
                    v.name as venue_name,
                    v.city,
                    v.state,
                    v.country,

                    -- Stage info
                    s.id as stage_id,
                    s.name as stage_name

                FROM User u
                LEFT JOIN Userperformance up ON u.id = up.user
                LEFT JOIN Performance p ON up.performance = p.id
                LEFT JOIN Artist a ON p.artist = a.id
                LEFT JOIN Event e ON p.event = e.id
                LEFT JOIN Venue v ON e.venue = v.id
                LEFT JOIN Stage s ON p.stage = s.id

                WHERE u.id = %s

                ORDER BY e.startdate, p.starttime
            """, (user_id,))

            results = cursor.fetchall()

            if not results:
                return None

            # Organize data
            user_info = {
                'user_id': results[0]['user_id'],
                'firstname': results[0]['firstname'],
                'lastname': results[0]['lastname'],
                'handle': results[0]['handle'],
                'email': results[0]['email'],
                'gender': results[0]['gender'],
                'birthday': str(results[0]['birthday']) if results[0]['birthday'] else None,
                'signup_timestamp': str(results[0]['signup_timestamp']) if results[0]['signup_timestamp'] else None,
                'performances': []
            }

            # Group performances
            for row in results:
                if row['performance_id']:  # Only if user has rated performances
                    performance = {
                        'performance_id': row['performance_id'],
                        'rating_added_date': str(row['rating_added_date']) if row['rating_added_date'] else None,
                        'ratings': {
                            'see': row['see'],
                            'love': row['love'],
                            'talent': row['talent'],
                            'presence': row['presence'],
                            'presentation': row['presentation'],
                            'energy': row['energy'],
                            'fun': row['fun']
                        },
                        'starttime': str(row['starttime']) if row['starttime'] else None,
                        'endtime': str(row['endtime']) if row['endtime'] else None,
                        'video': row['performance_video'],
                        'artist': {
                            'id': row['artist_id'],
                            'name': row['artist_name'],
                            'genre': row['genre'],
                            'genre2': row['genre2'],
                            'genre3': row['genre3'],
                            'homepage': row['artist_homepage'],
                            'facebook': row['artist_facebook'],
                            'twitter': row['artist_twitter']
                        },
                        'event': {
                            'id': row['event_id'],
                            'name': row['event_name'],
                            'year': row['year'],
                            'startdate': str(row['event_start']) if row['event_start'] else None,
                            'enddate': str(row['event_end']) if row['event_end'] else None
                        },
                        'venue': {
                            'id': row['venue_id'],
                            'name': row['venue_name'],
                            'city': row['city'],
                            'state': row['state'],
                            'country': row['country']
                        },
                        'stage': {
                            'id': row['stage_id'],
                            'name': row['stage_name']
                        }
                    }
                    user_info['performances'].append(performance)

            return user_info

        except Exception as e:
            print(f"Error getting user profile: {e}")
            return None

# Global database connector
db = DatabaseConnector()

class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """Handle GET requests"""
        if self.path == '/':
            self.serve_main_page()
        elif self.path == '/api/users':
            self.serve_users_list()
        elif self.path.startswith('/api/user/'):
            user_id = self.path.split('/')[-1]
            self.serve_user_profile(user_id)
        elif self.path == '/api/connect':
            self.test_connection()
        else:
            self.send_error(404)

    def serve_main_page(self):
        """Serve the main HTML page"""
        html = """
<!DOCTYPE html>
<html>
<head>
    <title>Festival User Profile Viewer</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif; margin: 0; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; }
        .container { max-width: 1200px; margin: 0 auto; padding: 20px; }
        .header { background: rgba(255,255,255,0.95); padding: 20px; border-radius: 12px; margin-bottom: 20px; box-shadow: 0 4px 20px rgba(0,0,0,0.1); }
        .header h1 { margin: 0; color: #333; font-size: 2.5rem; }
        .header p { margin: 10px 0 0 0; color: #666; }

        .status-card { background: rgba(255,255,255,0.95); padding: 15px; border-radius: 8px; margin: 10px 0; }
        .status-success { border-left: 4px solid #4CAF50; }
        .status-error { border-left: 4px solid #f44336; }

        .users-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 15px; margin: 20px 0; }
        .user-card { background: rgba(255,255,255,0.95); padding: 20px; border-radius: 12px; cursor: pointer; transition: all 0.3s ease; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        .user-card:hover { transform: translateY(-2px); box-shadow: 0 4px 20px rgba(0,0,0,0.15); }
        .user-name { font-size: 1.2rem; font-weight: 600; color: #333; margin-bottom: 5px; }
        .user-handle { color: #667eea; font-weight: 500; margin-bottom: 5px; }
        .user-email { color: #666; font-size: 0.9rem; }

        .profile-section { background: rgba(255,255,255,0.95); border-radius: 12px; padding: 25px; margin: 20px 0; box-shadow: 0 4px 20px rgba(0,0,0,0.1); }
        .profile-header { display: flex; align-items: center; margin-bottom: 25px; padding-bottom: 20px; border-bottom: 2px solid #f0f0f0; }
        .profile-avatar { width: 80px; height: 80px; border-radius: 50%; background: linear-gradient(135deg, #667eea, #764ba2); display: flex; align-items: center; justify-content: center; color: white; font-size: 2rem; font-weight: bold; margin-right: 20px; }
        .profile-info h2 { margin: 0 0 10px 0; color: #333; font-size: 1.8rem; }
        .profile-info p { margin: 5px 0; color: #666; }

        .performances-grid { display: grid; gap: 20px; }
        .performance-card { background: #f8f9ff; border: 1px solid #e1e5f0; border-radius: 10px; padding: 20px; position: relative; overflow: hidden; }
        .performance-card::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 4px; background: linear-gradient(90deg, #667eea, #764ba2); }

        .performance-header { display: flex; justify-content: between; align-items: start; margin-bottom: 15px; }
        .artist-name { font-size: 1.3rem; font-weight: 600; color: #333; margin-bottom: 5px; }
        .event-info { color: #667eea; font-weight: 500; }
        .performance-time { color: #666; font-size: 0.9rem; }

        .ratings-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(80px, 1fr)); gap: 10px; margin: 15px 0; }
        .rating-item { text-align: center; background: rgba(255,255,255,0.7); padding: 10px; border-radius: 6px; }
        .rating-value { font-size: 1.2rem; font-weight: bold; color: #667eea; }
        .rating-label { font-size: 0.8rem; color: #666; text-transform: uppercase; }

        .venue-info { display: flex; gap: 15px; margin-top: 15px; font-size: 0.9rem; color: #666; }
        .venue-info span { background: rgba(255,255,255,0.7); padding: 5px 10px; border-radius: 4px; }

        .hidden { display: none; }
        .loading { text-align: center; padding: 40px; color: #666; }

        .back-btn { background: #667eea; color: white; border: none; padding: 10px 20px; border-radius: 6px; cursor: pointer; margin-bottom: 20px; }
        .back-btn:hover { background: #5a6fd8; }

        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin: 20px 0; }
        .stat-card { background: rgba(255,255,255,0.8); padding: 15px; border-radius: 8px; text-align: center; }
        .stat-number { font-size: 2rem; font-weight: bold; color: #667eea; }
        .stat-label { color: #666; font-size: 0.9rem; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎵 Festival User Profile Viewer</h1>
            <p>Explore user profiles and their music festival performance ratings</p>
        </div>

        <div id="connection-status"></div>

        <div id="users-section">
            <div id="users-loading" class="loading">Loading users...</div>
            <div id="users-list" class="users-grid hidden"></div>
        </div>

        <div id="profile-section" class="hidden">
            <button class="back-btn" onclick="showUsersList()">← Back to Users</button>
            <div id="profile-content"></div>
        </div>
    </div>

    <script>
        let currentUser = null;

        // Test database connection on load
        window.onload = function() {
            testConnection();
        };

        async function testConnection() {
            try {
                const response = await fetch('/api/connect');
                const result = await response.json();

                const statusDiv = document.getElementById('connection-status');
                if (result.success) {
                    statusDiv.innerHTML = '<div class="status-card status-success">✅ Connected to database successfully</div>';
                    loadUsers();
                } else {
                    statusDiv.innerHTML = '<div class="status-card status-error">❌ Database connection failed: ' + result.message + '</div>';
                }
            } catch (error) {
                document.getElementById('connection-status').innerHTML =
                    '<div class="status-card status-error">❌ Connection test failed: ' + error.message + '</div>';
            }
        }

        async function loadUsers() {
            try {
                const response = await fetch('/api/users');
                const users = await response.json();

                const usersHtml = users.map(user => `
                    <div class="user-card" onclick="loadUserProfile(${user.id})">
                        <div class="user-name">${user.firstname} ${user.lastname}</div>
                        <div class="user-handle">@${user.handle || 'no-handle'}</div>
                        <div class="user-email">${user.email}</div>
                    </div>
                `).join('');

                document.getElementById('users-loading').classList.add('hidden');
                document.getElementById('users-list').innerHTML = usersHtml;
                document.getElementById('users-list').classList.remove('hidden');

            } catch (error) {
                document.getElementById('users-loading').innerHTML = 'Error loading users: ' + error.message;
            }
        }

        async function loadUserProfile(userId) {
            currentUser = userId;
            document.getElementById('users-section').classList.add('hidden');
            document.getElementById('profile-section').classList.remove('hidden');
            document.getElementById('profile-content').innerHTML = '<div class="loading">Loading user profile...</div>';

            try {
                const response = await fetch(`/api/user/${userId}`);
                const user = await response.json();

                if (!user) {
                    document.getElementById('profile-content').innerHTML = '<div class="status-card status-error">User not found</div>';
                    return;
                }

                const initials = (user.firstname.charAt(0) + user.lastname.charAt(0)).toUpperCase();
                const totalPerformances = user.performances.length;
                const avgRating = totalPerformances > 0 ?
                    user.performances.reduce((sum, p) => sum + (p.ratings.fun || 0), 0) / totalPerformances : 0;

                const performancesHtml = user.performances.map(perf => `
                    <div class="performance-card">
                        <div class="performance-header">
                            <div>
                                <div class="artist-name">${perf.artist.name}</div>
                                <div class="event-info">${perf.event.name} ${perf.event.year}</div>
                                <div class="performance-time">${perf.starttime} - ${perf.endtime}</div>
                            </div>
                        </div>

                        <div class="ratings-grid">
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.see || 0}</div>
                                <div class="rating-label">See</div>
                            </div>
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.love || 0}</div>
                                <div class="rating-label">Love</div>
                            </div>
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.talent || 0}</div>
                                <div class="rating-label">Talent</div>
                            </div>
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.presence || 0}</div>
                                <div class="rating-label">Presence</div>
                            </div>
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.presentation || 0}</div>
                                <div class="rating-label">Present</div>
                            </div>
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.energy || 0}</div>
                                <div class="rating-label">Energy</div>
                            </div>
                            <div class="rating-item">
                                <div class="rating-value">${perf.ratings.fun || 0}</div>
                                <div class="rating-label">Fun</div>
                            </div>
                        </div>

                        <div class="venue-info">
                            <span>📍 ${perf.venue.name}, ${perf.venue.city}, ${perf.venue.state}</span>
                            <span>🎪 ${perf.stage.name}</span>
                            ${perf.artist.genre ? `<span>🎵 ${perf.artist.genre}</span>` : ''}
                        </div>
                    </div>
                `).join('');

                const profileHtml = `
                    <div class="profile-section">
                        <div class="profile-header">
                            <div class="profile-avatar">${initials}</div>
                            <div class="profile-info">
                                <h2>${user.firstname} ${user.lastname}</h2>
                                <p><strong>Handle:</strong> @${user.handle || 'none'}</p>
                                <p><strong>Email:</strong> ${user.email}</p>
                                <p><strong>Member since:</strong> ${user.signup_timestamp || 'Unknown'}</p>
                            </div>
                        </div>

                        <div class="stats-grid">
                            <div class="stat-card">
                                <div class="stat-number">${totalPerformances}</div>
                                <div class="stat-label">Performances Rated</div>
                            </div>
                            <div class="stat-card">
                                <div class="stat-number">${avgRating.toFixed(1)}</div>
                                <div class="stat-label">Avg Fun Rating</div>
                            </div>
                            <div class="stat-card">
                                <div class="stat-number">${new Set(user.performances.map(p => p.event.id)).size}</div>
                                <div class="stat-label">Events Attended</div>
                            </div>
                            <div class="stat-card">
                                <div class="stat-number">${new Set(user.performances.map(p => p.artist.id)).size}</div>
                                <div class="stat-label">Artists Seen</div>
                            </div>
                        </div>
                    </div>

                    <div class="profile-section">
                        <h3>Performance Ratings (${totalPerformances} total)</h3>
                        <div class="performances-grid">
                            ${performancesHtml}
                        </div>
                    </div>
                `;

                document.getElementById('profile-content').innerHTML = profileHtml;

            } catch (error) {
                document.getElementById('profile-content').innerHTML =
                    '<div class="status-card status-error">Error loading profile: ' + error.message + '</div>';
            }
        }

        function showUsersList() {
            document.getElementById('profile-section').classList.add('hidden');
            document.getElementById('users-section').classList.remove('hidden');
        }
    </script>
</body>
</html>
        """

        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        self.wfile.write(html.encode())

    def test_connection(self):
        """Test database connection"""
        success, message = db.connect()
        self.send_json_response({"success": success, "message": message})

    def serve_users_list(self):
        """Serve users list as JSON"""
        users = db.get_users_list()
        self.send_json_response(users)

    def serve_user_profile(self, user_id):
        """Serve user profile as JSON"""
        try:
            user_id = int(user_id)
            profile = db.get_user_profile(user_id)
            self.send_json_response(profile)
        except ValueError:
            self.send_json_response({"error": "Invalid user ID"})

    def send_json_response(self, data):
        """Send JSON response"""
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, default=str).encode())

def main():
    print("🎵 Starting Festival User Profile Viewer...")
    print("📋 Make sure MAMP is running with MySQL on port 8889")
    print("🌐 Open your browser and go to: http://localhost:8002")
    print()

    server = HTTPServer(('localhost', 8002), WebHandler)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n👋 Shutting down server...")
        server.shutdown()

if __name__ == "__main__":
    main()
