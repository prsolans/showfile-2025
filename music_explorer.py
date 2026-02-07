#!/usr/bin/env python3
"""
Simple Web-based SQL Explorer using only built-in Python libraries
"""

import sqlite3
import pandas as pd
import re
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse
import os

class SQLDataExplorer:
    def __init__(self):
        self.conn = None
        self.tables = []
        self.raw_data = {}

    def load_sql_file(self, file_path):
        """Load SQL file and parse it"""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                sql_content = f.read()

            # Create in-memory SQLite database
            self.conn = sqlite3.connect(':memory:')

            # Try to clean and execute
            cleaned_sql = self.clean_mysql_syntax(sql_content)

            try:
                self.conn.executescript(cleaned_sql)
                self.tables = self.get_table_names()
                return True, f"Successfully loaded {len(self.tables)} tables"
            except Exception as e:
                # Fall back to manual parsing
                return self.parse_sql_manually(sql_content)

        except Exception as e:
            return False, f"Error loading SQL: {str(e)}"

    def clean_mysql_syntax(self, sql_content):
        """Clean MySQL syntax for SQLite"""
        lines = sql_content.split('\n')
        cleaned_lines = []

        for line in lines:
            line = line.strip()
            if not line or line.startswith('--') or line.startswith('/*'):
                continue
            if any(line.upper().startswith(cmd) for cmd in ['SET ', 'LOCK ', 'UNLOCK ', '/*!']):
                continue

            # Clean MySQL-specific syntax
            line = re.sub(r'`([^`]+)`', r'\1', line)
            line = re.sub(r'\s+ENGINE=\w+', '', line, flags=re.IGNORECASE)
            line = re.sub(r'\s+AUTO_INCREMENT=\d+', '', line, flags=re.IGNORECASE)
            line = re.sub(r'\s+DEFAULT CHARSET=\w+', '', line, flags=re.IGNORECASE)

            cleaned_lines.append(line)

        return '\n'.join(cleaned_lines)

    def parse_sql_manually(self, sql_content):
        """Manual parsing for complex SQL dumps"""
        try:
            insert_pattern = r'INSERT INTO\s+`?(\w+)`?.*?VALUES\s*\((.*?)\);'
            matches = re.findall(insert_pattern, sql_content, re.DOTALL | re.IGNORECASE)

            for table_name, values_str in matches:
                if table_name not in self.raw_data:
                    self.raw_data[table_name] = []

                values = self.parse_values(values_str)
                self.raw_data[table_name].append(values)

            self.tables = list(self.raw_data.keys())

            if self.tables:
                return True, f"Parsed {len(self.tables)} tables with raw data"
            else:
                return False, "No data could be extracted"

        except Exception as e:
            return False, f"Error parsing SQL: {str(e)}"

    def parse_values(self, values_str):
        """Parse VALUES clause"""
        values = []
        current_value = ""
        in_quotes = False
        quote_char = None

        for char in values_str:
            if not in_quotes and char in ("'", '"'):
                in_quotes = True
                quote_char = char
            elif in_quotes and char == quote_char:
                in_quotes = False
            elif not in_quotes and char == ',':
                values.append(current_value.strip().strip("'\""))
                current_value = ""
                continue
            current_value += char

        if current_value.strip():
            values.append(current_value.strip().strip("'\""))

        return values

    def get_table_names(self):
        """Get list of tables"""
        if self.conn:
            cursor = self.conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            return [row[0] for row in cursor.fetchall()]
        return list(self.raw_data.keys())

    def get_table_data(self, table_name, limit=50):
        """Get data from a table"""
        if self.conn:
            try:
                query = f"SELECT * FROM {table_name} LIMIT {limit}"
                cursor = self.conn.cursor()
                cursor.execute(query)
                rows = cursor.fetchall()
                columns = [description[0] for description in cursor.description]
                return {"columns": columns, "data": rows}
            except:
                pass

        # Fall back to raw data
        if table_name in self.raw_data:
            data = self.raw_data[table_name][:limit]
            columns = [f"col_{i}" for i in range(len(data[0]) if data else 0)]
            return {"columns": columns, "data": data}

        return {"columns": [], "data": []}

# Global explorer instance
explorer = SQLDataExplorer()

class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """Handle GET requests"""
        path = self.path.split('?')[0]

        if path == '/':
            self.serve_main_page()
        elif path == '/api/tables':
            self.serve_tables_api()
        elif path.startswith('/api/table/'):
            table_name = path.split('/')[-1]
            self.serve_table_data(table_name)
        else:
            self.send_error(404)

    def do_POST(self):
        """Handle POST requests"""
        if self.path == '/api/upload':
            self.handle_file_upload()
        else:
            self.send_error(404)

    def serve_main_page(self):
        """Serve the main HTML page"""
        html = """
<!DOCTYPE html>
<html>
<head>
    <title>SQL Data Explorer</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; }
        .header { color: #333; border-bottom: 2px solid #007bff; padding-bottom: 10px; }
        .upload-area { border: 2px dashed #007bff; padding: 20px; text-align: center; margin: 20px 0; border-radius: 8px; }
        .table-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; margin: 20px 0; }
        .table-card { background: #f8f9fa; border: 1px solid #dee2e6; padding: 15px; border-radius: 5px; cursor: pointer; }
        .table-card:hover { background: #e9ecef; }
        .data-table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        .data-table th, .data-table td { border: 1px solid #ddd; padding: 8px; text-align: left; }
        .data-table th { background: #007bff; color: white; }
        .data-table tr:nth-child(even) { background: #f2f2f2; }
        .hidden { display: none; }
        .error { color: red; padding: 10px; background: #ffe6e6; border-radius: 5px; }
        .success { color: green; padding: 10px; background: #e6ffe6; border-radius: 5px; }
    </style>
</head>
<body>
    <div class="container">
        <h1 class="header">🎵 SQL Data Explorer</h1>

        <div id="upload-section">
            <div class="upload-area">
                <h3>Upload your SQL file</h3>
                <input type="file" id="file-input" accept=".sql" style="margin: 10px;">
                <br>
                <button onclick="uploadFile()" style="padding: 10px 20px; background: #007bff; color: white; border: none; border-radius: 5px; cursor: pointer;">Load Data</button>
            </div>
            <div id="upload-status"></div>
        </div>

        <div id="data-section" class="hidden">
            <h2>Database Tables</h2>
            <div id="tables-list" class="table-list"></div>

            <div id="table-data-section" class="hidden">
                <h3 id="table-title">Table Data</h3>
                <div id="table-content"></div>
            </div>
        </div>
    </div>

    <script>
        async function uploadFile() {
            const fileInput = document.getElementById('file-input');
            const file = fileInput.files[0];

            if (!file) {
                alert('Please select a file');
                return;
            }

            const formData = new FormData();
            formData.append('file', file);

            try {
                document.getElementById('upload-status').innerHTML = '<div class="success">Uploading and processing...</div>';

                const response = await fetch('/api/upload', {
                    method: 'POST',
                    body: formData
                });

                const result = await response.json();

                if (result.success) {
                    document.getElementById('upload-status').innerHTML = '<div class="success">' + result.message + '</div>';
                    document.getElementById('data-section').classList.remove('hidden');
                    loadTables();
                } else {
                    document.getElementById('upload-status').innerHTML = '<div class="error">' + result.message + '</div>';
                }
            } catch (error) {
                document.getElementById('upload-status').innerHTML = '<div class="error">Upload failed: ' + error.message + '</div>';
            }
        }

        async function loadTables() {
            try {
                const response = await fetch('/api/tables');
                const tables = await response.json();

                const tablesHtml = tables.map(table =>
                    `<div class="table-card" onclick="loadTableData('${table.name}')">
                        <h4>${table.name}</h4>
                        <p>${table.rows} rows</p>
                    </div>`
                ).join('');

                document.getElementById('tables-list').innerHTML = tablesHtml;
            } catch (error) {
                console.error('Failed to load tables:', error);
            }
        }

        async function loadTableData(tableName) {
            try {
                const response = await fetch(`/api/table/${tableName}`);
                const tableData = await response.json();

                document.getElementById('table-title').textContent = `${tableName} Data`;

                let html = '<table class="data-table"><thead><tr>';
                tableData.columns.forEach(col => {
                    html += `<th>${col}</th>`;
                });
                html += '</tr></thead><tbody>';

                tableData.data.forEach(row => {
                    html += '<tr>';
                    row.forEach(cell => {
                        html += `<td>${cell || ''}</td>`;
                    });
                    html += '</tr>';
                });

                html += '</tbody></table>';

                document.getElementById('table-content').innerHTML = html;
                document.getElementById('table-data-section').classList.remove('hidden');

                // Scroll to table
                document.getElementById('table-data-section').scrollIntoView({ behavior: 'smooth' });

            } catch (error) {
                console.error('Failed to load table data:', error);
            }
        }
    </script>
</body>
</html>
        """

        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        self.wfile.write(html.encode())

    def serve_tables_api(self):
        """Serve tables list as JSON"""
        tables_info = []
        for table in explorer.tables:
            row_count = len(explorer.raw_data.get(table, []))
            tables_info.append({"name": table, "rows": row_count})

        self.send_json_response(tables_info)

    def serve_table_data(self, table_name):
        """Serve table data as JSON"""
        data = explorer.get_table_data(table_name)
        self.send_json_response(data)

    def handle_file_upload(self):
        """Handle file upload"""
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)

        # Simple multipart parsing (basic implementation)
        try:
            # Extract file content from multipart data
            boundary = self.headers['Content-Type'].split('boundary=')[1]
            parts = post_data.split(f'--{boundary}'.encode())

            for part in parts:
                if b'filename=' in part:
                    # Extract file content
                    file_content = part.split(b'\r\n\r\n', 1)[1].split(b'\r\n--')[0]

                    # Save temporarily and process
                    temp_file = 'temp_upload.sql'
                    with open(temp_file, 'wb') as f:
                        f.write(file_content)

                    success, message = explorer.load_sql_file(temp_file)

                    # Clean up
                    if os.path.exists(temp_file):
                        os.remove(temp_file)

                    self.send_json_response({"success": success, "message": message})
                    return

            self.send_json_response({"success": False, "message": "No file found in upload"})

        except Exception as e:
            self.send_json_response({"success": False, "message": f"Upload error: {str(e)}"})

    def send_json_response(self, data):
        """Send JSON response"""
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

def main():
    print("Starting SQL Data Explorer Web Server...")
    print("Open your browser and go to: http://localhost:8000")

    server = HTTPServer(('localhost', 8000), WebHandler)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()

if __name__ == "__main__":
    main()
