#!/usr/bin/env python3
"""
Simple SQL Structure Viewer - Focus on understanding the data structure first
"""

import re
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
import os

class SQLAnalyzer:
    def __init__(self):
        self.tables = {}
        self.sample_data = {}

    def analyze_sql_file(self, file_path):
        """Analyze SQL file structure without trying to parse all data"""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            # Extract CREATE TABLE statements
            self.extract_table_structures(content)

            # Extract a few sample INSERT statements for each table
            self.extract_sample_data(content)

            return True, f"Analyzed {len(self.tables)} tables"

        except Exception as e:
            return False, f"Error analyzing SQL: {str(e)}"

    def extract_table_structures(self, content):
        """Extract CREATE TABLE statements to understand column structure"""
        # Find CREATE TABLE statements
        create_pattern = r'CREATE TABLE\s+`?(\w+)`?\s*\((.*?)\)\s*(?:ENGINE=.*?)?;'
        matches = re.findall(create_pattern, content, re.DOTALL | re.IGNORECASE)

        for table_name, columns_def in matches:
            columns = []

            # Parse column definitions
            for line in columns_def.split('\n'):
                line = line.strip().rstrip(',')
                if line and not line.upper().startswith(('PRIMARY KEY', 'KEY ', 'INDEX', 'UNIQUE', 'CONSTRAINT')):
                    # Extract column name and type
                    parts = line.split()
                    if parts:
                        col_name = parts[0].strip('`')
                        col_type = parts[1] if len(parts) > 1 else 'UNKNOWN'

                        # Clean up type info
                        col_type = re.sub(r'\([^)]*\)', '', col_type)
                        col_type = col_type.split()[0]

                        columns.append({
                            'name': col_name,
                            'type': col_type,
                            'definition': line
                        })

            if columns:
                self.tables[table_name] = {
                    'columns': columns,
                    'column_count': len(columns)
                }

    def extract_sample_data(self, content):
        """Extract sample data for each table"""
        # Find INSERT statements
        insert_pattern = r'INSERT INTO\s+`?(\w+)`?\s*(?:\([^)]+\))?\s*VALUES\s*\((.*?)\);'
        matches = re.findall(insert_pattern, content, re.DOTALL | re.IGNORECASE)

        for table_name, values_str in matches:
            if table_name not in self.sample_data:
                self.sample_data[table_name] = []

            # Store raw values string for inspection
            if len(self.sample_data[table_name]) < 3:  # Only keep first 3 samples
                self.sample_data[table_name].append({
                    'raw_values': values_str[:500] + ('...' if len(values_str) > 500 else ''),
                    'value_count': values_str.count(',') + 1
                })

# Global analyzer instance
analyzer = SQLAnalyzer()

class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """Handle GET requests"""
        if self.path == '/':
            self.serve_main_page()
        elif self.path == '/api/structure':
            self.serve_structure_api()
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
    <title>SQL Structure Analyzer</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }
        .container { max-width: 1400px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; }
        .header { color: #333; border-bottom: 2px solid #007bff; padding-bottom: 10px; margin-bottom: 20px; }
        .upload-area { border: 2px dashed #007bff; padding: 20px; text-align: center; margin: 20px 0; border-radius: 8px; }
        .table-section { margin: 20px 0; border: 1px solid #ddd; border-radius: 8px; overflow: hidden; }
        .table-header { background: #007bff; color: white; padding: 15px; font-weight: bold; cursor: pointer; }
        .table-content { padding: 15px; display: none; }
        .table-content.expanded { display: block; }
        .column-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 10px; }
        .column-item { background: #f8f9fa; padding: 10px; border-radius: 5px; border-left: 4px solid #007bff; }
        .column-name { font-weight: bold; color: #333; }
        .column-type { color: #666; font-style: italic; }
        .sample-data { background: #fff3cd; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .sample-data pre { white-space: pre-wrap; word-wrap: break-word; margin: 0; font-size: 12px; }
        .hidden { display: none; }
        .error { color: red; padding: 10px; background: #ffe6e6; border-radius: 5px; }
        .success { color: green; padding: 10px; background: #e6ffe6; border-radius: 5px; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }
        .stat-card { background: #e3f2fd; padding: 15px; border-radius: 8px; text-align: center; }
        .stat-number { font-size: 24px; font-weight: bold; color: #1976d2; }
        .stat-label { color: #666; font-size: 14px; }
    </style>
</head>
<body>
    <div class="container">
        <h1 class="header">🔍 SQL Structure Analyzer</h1>

        <div id="upload-section">
            <div class="upload-area">
                <h3>Upload your SQL file to analyze structure</h3>
                <p>This will show you the actual table schemas and help identify the correct column mappings</p>
                <input type="file" id="file-input" accept=".sql" style="margin: 10px;">
                <br>
                <button onclick="uploadFile()" style="padding: 10px 20px; background: #007bff; color: white; border: none; border-radius: 5px; cursor: pointer;">Analyze Structure</button>
            </div>
            <div id="upload-status"></div>
        </div>

        <div id="results-section" class="hidden">
            <h2>Database Structure Analysis</h2>
            <div id="stats-section" class="stats"></div>
            <div id="tables-section"></div>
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
                document.getElementById('upload-status').innerHTML = '<div class="success">Analyzing structure...</div>';

                const response = await fetch('/api/upload', {
                    method: 'POST',
                    body: formData
                });

                const result = await response.json();

                if (result.success) {
                    document.getElementById('upload-status').innerHTML = '<div class="success">' + result.message + '</div>';
                    document.getElementById('results-section').classList.remove('hidden');
                    loadStructure();
                } else {
                    document.getElementById('upload-status').innerHTML = '<div class="error">' + result.message + '</div>';
                }
            } catch (error) {
                document.getElementById('upload-status').innerHTML = '<div class="error">Analysis failed: ' + error.message + '</div>';
            }
        }

        async function loadStructure() {
            try {
                const response = await fetch('/api/structure');
                const data = await response.json();

                // Show stats
                const statsHtml = `
                    <div class="stat-card">
                        <div class="stat-number">${Object.keys(data.tables).length}</div>
                        <div class="stat-label">Tables Found</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${Object.values(data.tables).reduce((sum, t) => sum + t.column_count, 0)}</div>
                        <div class="stat-label">Total Columns</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${Object.keys(data.sample_data).length}</div>
                        <div class="stat-label">Tables with Data</div>
                    </div>
                `;
                document.getElementById('stats-section').innerHTML = statsHtml;

                // Show tables
                const tablesHtml = Object.entries(data.tables).map(([tableName, tableInfo]) => {
                    const columnsHtml = tableInfo.columns.map(col => `
                        <div class="column-item">
                            <div class="column-name">${col.name}</div>
                            <div class="column-type">${col.type}</div>
                            <div style="font-size: 12px; margin-top: 5px;">${col.definition}</div>
                        </div>
                    `).join('');

                    const sampleDataHtml = data.sample_data[tableName] ?
                        data.sample_data[tableName].map(sample => `
                            <div class="sample-data">
                                <strong>Sample VALUES (${sample.value_count} values):</strong>
                                <pre>${sample.raw_values}</pre>
                            </div>
                        `).join('') : '<p>No sample data found</p>';

                    return `
                        <div class="table-section">
                            <div class="table-header" onclick="toggleTable('${tableName}')">
                                📊 ${tableName} (${tableInfo.column_count} columns)
                            </div>
                            <div class="table-content" id="content-${tableName}">
                                <h4>Column Structure:</h4>
                                <div class="column-list">${columnsHtml}</div>
                                <h4>Sample Data:</h4>
                                ${sampleDataHtml}
                            </div>
                        </div>
                    `;
                }).join('');

                document.getElementById('tables-section').innerHTML = tablesHtml;

            } catch (error) {
                console.error('Failed to load structure:', error);
            }
        }

        function toggleTable(tableName) {
            const content = document.getElementById('content-' + tableName);
            content.classList.toggle('expanded');
        }
    </script>
</body>
</html>
        """

        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        self.wfile.write(html.encode())

    def serve_structure_api(self):
        """Serve structure analysis as JSON"""
        data = {
            'tables': analyzer.tables,
            'sample_data': analyzer.sample_data
        }
        self.send_json_response(data)

    def handle_file_upload(self):
        """Handle file upload"""
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)

        try:
            # Extract file content from multipart data
            boundary = self.headers['Content-Type'].split('boundary=')[1]
            parts = post_data.split(f'--{boundary}'.encode())

            for part in parts:
                if b'filename=' in part:
                    file_content = part.split(b'\r\n\r\n', 1)[1].split(b'\r\n--')[0]

                    temp_file = 'temp_upload.sql'
                    with open(temp_file, 'wb') as f:
                        f.write(file_content)

                    success, message = analyzer.analyze_sql_file(temp_file)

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
    print("Starting SQL Structure Analyzer...")
    print("Open your browser and go to: http://localhost:8001")

    server = HTTPServer(('localhost', 8001), WebHandler)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()

if __name__ == "__main__":
    main()
