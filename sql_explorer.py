#!/usr/bin/env python3
"""
Enhanced SQL Data Explorer - Better handling of phpMyAdmin SQL dumps
"""

import sqlite3
import pandas as pd
import re
import os
from typing import List, Dict, Any, Tuple

class SQLDataExplorer:
    def __init__(self, sql_file_path: str):
        self.sql_file_path = sql_file_path
        self.conn = None
        self.tables = []
        self.raw_data = {}
        self.setup_database()

    def setup_database(self):
        """Create SQLite database from SQL dump"""
        print(f"Loading SQL file: {self.sql_file_path}")

        try:
            with open(self.sql_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                sql_content = f.read()

            print("Parsing SQL dump...")

            # Try multiple approaches
            success = False

            # Approach 1: Clean and execute
            try:
                cleaned_sql = self.aggressive_mysql_cleanup(sql_content)
                self.conn = sqlite3.connect(':memory:')
                self.conn.executescript(cleaned_sql)
                self.tables = self.get_table_names()
                if self.tables:
                    success = True
                    print(f"✓ Successfully loaded {len(self.tables)} tables via cleaned SQL")
            except Exception as e:
                print(f"Cleaned SQL approach failed: {e}")

            # Approach 2: Parse structure and data separately
            if not success:
                try:
                    self.parse_sql_manually(sql_content)
                    if self.tables:
                        success = True
                        print(f"✓ Successfully parsed {len(self.tables)} tables manually")
                except Exception as e:
                    print(f"Manual parsing failed: {e}")

            # Approach 3: Extract just the data
            if not success:
                self.extract_data_only(sql_content)
                if self.raw_data:
                    success = True
                    print(f"✓ Extracted data from {len(self.raw_data)} tables")

            if not success:
                print("❌ Could not parse SQL file. Let's examine its structure...")
                self.analyze_file_structure(sql_content)

        except Exception as e:
            print(f"Error reading SQL file: {e}")

    def aggressive_mysql_cleanup(self, sql_content: str) -> str:
        """Aggressively clean MySQL syntax for SQLite"""
        lines = sql_content.split('\n')
        cleaned_lines = []

        skip_until_semicolon = False
        in_create_table = False

        for line in lines:
            line = line.strip()

            # Skip empty lines and comments
            if not line or line.startswith('--') or line.startswith('/*') or line.startswith('*/'):
                continue

            # Skip MySQL-specific statements entirely
            if any(line.upper().startswith(cmd) for cmd in [
                'SET ', 'LOCK ', 'UNLOCK ', '/*!', 'DROP TABLE IF EXISTS'
            ]):
                skip_until_semicolon = True
                continue

            if skip_until_semicolon:
                if line.endswith(';'):
                    skip_until_semicolon = False
                continue

            # Clean up CREATE TABLE statements
            if line.upper().startswith('CREATE TABLE'):
                in_create_table = True
                # Remove backticks and clean table name
                line = re.sub(r'`([^`]+)`', r'\1', line)
                cleaned_lines.append(line)
                continue

            if in_create_table:
                if line == ');' or line.endswith(') ENGINE=') or 'ENGINE=' in line:
                    cleaned_lines.append(');')
                    in_create_table = False
                    continue

                # Clean column definitions
                line = re.sub(r'`([^`]+)`', r'\1', line)  # Remove backticks
                line = re.sub(r'\s+AUTO_INCREMENT', '', line, flags=re.IGNORECASE)
                line = re.sub(r'\s+COLLATE \w+', '', line, flags=re.IGNORECASE)
                line = re.sub(r'\s+CHARACTER SET \w+', '', line, flags=re.IGNORECASE)
                line = re.sub(r'\s+COMMENT \'[^\']*\'', '', line, flags=re.IGNORECASE)

                # Convert MySQL types to SQLite types
                line = re.sub(r'\bTINYINT\b', 'INTEGER', line, flags=re.IGNORECASE)
                line = re.sub(r'\bSMALLINT\b', 'INTEGER', line, flags=re.IGNORECASE)
                line = re.sub(r'\bMEDIUMINT\b', 'INTEGER', line, flags=re.IGNORECASE)
                line = re.sub(r'\bBIGINT\b', 'INTEGER', line, flags=re.IGNORECASE)
                line = re.sub(r'\bTEXT\b', 'TEXT', line, flags=re.IGNORECASE)
                line = re.sub(r'\bLONGTEXT\b', 'TEXT', line, flags=re.IGNORECASE)
                line = re.sub(r'\bMEDIUMTEXT\b', 'TEXT', line, flags=re.IGNORECASE)
                line = re.sub(r'\bVARCHAR\([^)]+\)', 'TEXT', line, flags=re.IGNORECASE)

                cleaned_lines.append(line)
                continue

            # Handle INSERT statements
            if line.upper().startswith('INSERT INTO'):
                line = re.sub(r'`([^`]+)`', r'\1', line)  # Remove backticks
                cleaned_lines.append(line)
                continue

            # Keep other lines as-is
            cleaned_lines.append(line)

        return '\n'.join(cleaned_lines)

    def parse_sql_manually(self, sql_content: str):
        """Manually parse CREATE TABLE and INSERT statements"""
        self.conn = sqlite3.connect(':memory:')
        cursor = self.conn.cursor()

        # Extract CREATE TABLE statements
        create_pattern = r'CREATE TABLE\s+`?(\w+)`?\s*\((.*?)\)\s*(?:ENGINE=.*?)?;'
        creates = re.findall(create_pattern, sql_content, re.DOTALL | re.IGNORECASE)

        for table_name, columns_def in creates:
            # Simple column parsing
            columns = []
            for line in columns_def.split('\n'):
                line = line.strip().rstrip(',')
                if line and not line.upper().startswith(('PRIMARY KEY', 'KEY ', 'INDEX', 'UNIQUE')):
                    # Extract column name and basic type
                    parts = line.split()
                    if parts:
                        col_name = parts[0].strip('`')
                        col_type = 'TEXT'  # Default to TEXT for simplicity
                        if len(parts) > 1:
                            if 'INT' in parts[1].upper():
                                col_type = 'INTEGER'
                            elif any(t in parts[1].upper() for t in ['DECIMAL', 'FLOAT', 'DOUBLE']):
                                col_type = 'REAL'
                        columns.append(f"{col_name} {col_type}")

            if columns:
                create_sql = f"CREATE TABLE {table_name} ({', '.join(columns)});"
                try:
                    cursor.execute(create_sql)
                    self.tables.append(table_name)
                    print(f"Created table: {table_name}")
                except Exception as e:
                    print(f"Error creating table {table_name}: {e}")

        # Extract and execute INSERT statements
        insert_pattern = r'INSERT INTO\s+`?(\w+)`?[^;]*;'
        inserts = re.findall(insert_pattern, sql_content, re.DOTALL | re.IGNORECASE)

        # Find full INSERT statements
        for match in re.finditer(r'INSERT INTO\s+`?(\w+)`?.*?;', sql_content, re.DOTALL | re.IGNORECASE):
            insert_sql = match.group(0)
            # Clean backticks
            insert_sql = re.sub(r'`([^`]+)`', r'\1', insert_sql)
            try:
                cursor.execute(insert_sql)
            except Exception as e:
                print(f"Error inserting data: {e}")
                continue

        self.conn.commit()

    def extract_data_only(self, sql_content: str):
        """Extract data without worrying about schema"""
        print("Extracting raw data from INSERT statements...")

        # Find INSERT statements with a more flexible pattern
        insert_pattern = r'INSERT INTO\s+`?(\w+)`?\s*(?:\([^)]+\))?\s*VALUES\s*\((.*?)\);'
        matches = re.findall(insert_pattern, sql_content, re.DOTALL | re.IGNORECASE)

        for table_name, values_part in matches:
            if table_name not in self.raw_data:
                self.raw_data[table_name] = []

            # Parse values - this is simplified
            try:
                # Split by comma, but be careful with quoted strings
                values = self.parse_values(values_part)
                self.raw_data[table_name].append(values)
            except Exception as e:
                continue

        # Convert to DataFrames
        self.tables = list(self.raw_data.keys())

    def parse_values(self, values_str: str) -> List[str]:
        """Parse VALUES clause"""
        values = []
        current_value = ""
        in_quotes = False
        quote_char = None

        i = 0
        while i < len(values_str):
            char = values_str[i]

            if not in_quotes and char in ("'", '"'):
                in_quotes = True
                quote_char = char
                current_value += char
            elif in_quotes and char == quote_char:
                # Check if it's escaped
                if i + 1 < len(values_str) and values_str[i + 1] == quote_char:
                    current_value += char + char
                    i += 1
                else:
                    in_quotes = False
                    current_value += char
            elif not in_quotes and char == ',':
                values.append(current_value.strip())
                current_value = ""
            else:
                current_value += char

            i += 1

        if current_value.strip():
            values.append(current_value.strip())

        return values

    def analyze_file_structure(self, sql_content: str):
        """Analyze the SQL file structure to help debug"""
        lines = sql_content.split('\n')
        print(f"\nFile analysis:")
        print(f"Total lines: {len(lines)}")

        # Count different statement types
        creates = len(re.findall(r'CREATE TABLE', sql_content, re.IGNORECASE))
        inserts = len(re.findall(r'INSERT INTO', sql_content, re.IGNORECASE))
        sets = len(re.findall(r'^SET ', sql_content, re.MULTILINE | re.IGNORECASE))

        print(f"CREATE TABLE statements: {creates}")
        print(f"INSERT INTO statements: {inserts}")
        print(f"SET statements: {sets}")

        # Show first few lines
        print(f"\nFirst 10 lines:")
        for i, line in enumerate(lines[:10]):
            print(f"{i+1:2}: {line[:80]}...")

    def get_table_names(self) -> List[str]:
        """Get list of all tables"""
        if not self.conn:
            return list(self.raw_data.keys())

        cursor = self.conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        return [row[0] for row in cursor.fetchall()]

    def query(self, sql_query: str) -> pd.DataFrame:
        """Execute a SQL query"""
        if self.conn:
            try:
                return pd.read_sql_query(sql_query, self.conn)
            except Exception as e:
                print(f"Query error: {e}")
                return pd.DataFrame()
        else:
            # Use raw data
            return self.query_raw_data(sql_query)

    def query_raw_data(self, sql_query: str) -> pd.DataFrame:
        """Query raw data when no DB connection"""
        # Very basic SELECT * FROM table_name support
        match = re.search(r'SELECT\s+\*\s+FROM\s+(\w+)', sql_query, re.IGNORECASE)
        if match:
            table_name = match.group(1)
            if table_name in self.raw_data:
                return pd.DataFrame(self.raw_data[table_name])

        print("Only 'SELECT * FROM table_name' supported in raw data mode")
        return pd.DataFrame()

    def preview_table(self, table_name: str, limit: int = 10) -> pd.DataFrame:
        """Preview table data"""
        if table_name in self.raw_data:
            data = self.raw_data[table_name][:limit]
            return pd.DataFrame(data)
        else:
            return self.query(f"SELECT * FROM {table_name} LIMIT {limit}")

    def interactive_mode(self):
        """Interactive query mode"""
        print("\n" + "="*50)
        print("SQL Data Explorer - Interactive Mode")
        print("="*50)
        print("Available commands:")
        print("  'tables' - List all tables")
        print("  'preview <table_name>' - Show first 10 rows")
        print("  'show <table_name>' - Show all data")
        print("  'export' - Export data structure to file")
        print("  'export filename.txt' - Export to specific file")
        print("  'quit' - Exit")
        if self.conn:
            print("  Or enter any SQL query")
        print("="*50)

        while True:
            try:
                user_input = input("\nSQL> ").strip()

                if user_input.lower() == 'quit':
                    break
                elif user_input.lower() == 'tables':
                    print(f"Available tables: {', '.join(self.tables)}")
                    for table in self.tables:
                        if table in self.raw_data:
                            count = len(self.raw_data[table])
                            print(f"  {table}: {count} rows (raw data)")
                        else:
                            try:
                                result = self.query(f"SELECT COUNT(*) as count FROM {table}")
                                count = result.iloc[0]['count'] if not result.empty else 0
                                print(f"  {table}: {count} rows")
                            except:
                                print(f"  {table}: unknown rows")
                elif user_input.lower() == 'raw':
                    print("Raw data structure:")
                    for table, data in self.raw_data.items():
                        print(f"  {table}: {len(data)} rows")
                        if data:
                            print(f"    Sample: {data[0][:3]}...")
                elif user_input.lower() == 'export':
                    self.export_structure()
                elif user_input.lower().startswith('export '):
                    filename = user_input[7:].strip()
                    self.export_structure(filename)
                elif user_input.lower().startswith('preview '):
                    table_name = user_input[8:].strip()
                    if table_name in self.tables:
                        preview = self.preview_table(table_name)
                        print(f"\nPreview of '{table_name}':")
                        if not preview.empty:
                            print(preview.to_string(index=False))
                        else:
                            print("No data found")
                    else:
                        print(f"Table '{table_name}' not found")
                elif user_input.lower().startswith('show '):
                    table_name = user_input[5:].strip()
                    if table_name in self.tables:
                        if table_name in self.raw_data:
                            df = pd.DataFrame(self.raw_data[table_name])
                            print(f"\nAll data from '{table_name}' ({len(df)} rows):")
                            print(df.to_string(index=False))
                        else:
                            result = self.query(f"SELECT * FROM {table_name}")
                            print(f"\nAll data from '{table_name}':")
                            print(result.to_string(index=False))
                    else:
                        print(f"Table '{table_name}' not found")
                elif user_input and self.conn:
                    result = self.query(user_input)
                    if not result.empty:
                        print(f"\nQuery result ({len(result)} rows):")
                        print(result.to_string(index=False))
                    else:
                        print("No results returned")
                elif user_input:
                    print("SQL queries only available when database connection exists.")
                    print("Use 'preview table_name' or 'show table_name' to view data.")

            except KeyboardInterrupt:
                print("\nExiting...")
                break
            except Exception as e:
                print(f"Error: {e}")

    def export_structure(self, filename: str = "data_structure.txt"):
        """Export data structure to a file for sharing"""
        try:
            with open(filename, 'w') as f:
                f.write("SQL Data Structure Export\n")
                f.write("=" * 50 + "\n\n")

                f.write(f"Total tables found: {len(self.tables)}\n")
                f.write(f"Tables: {', '.join(self.tables)}\n\n")

                for table in self.tables:
                    f.write(f"TABLE: {table}\n")
                    f.write("-" * 40 + "\n")

                    # Get row count
                    if table in self.raw_data:
                        row_count = len(self.raw_data[table])
                        f.write(f"Rows: {row_count}\n")
                    else:
                        try:
                            result = self.query(f"SELECT COUNT(*) as count FROM {table}")
                            row_count = result.iloc[0]['count'] if not result.empty else 0
                            f.write(f"Rows: {row_count}\n")
                        except:
                            f.write("Rows: unknown\n")

                    # Get column structure only
                    try:
                        sample = self.preview_table(table, 1)
                        if not sample.empty:
                            f.write(f"Columns: {list(sample.columns)}\n")
                        else:
                            f.write("Columns: unable to determine\n")
                    except Exception as e:
                        f.write(f"Columns: error - {e}\n")

                    f.write("\n")

                # Add basic raw data info if available
                if self.raw_data:
                    f.write("\nRAW DATA INFO:\n")
                    f.write("=" * 50 + "\n")
                    for table, data in self.raw_data.items():
                        f.write(f"{table}: {len(data)} rows, {len(data[0]) if data else 0} columns\n")

            print(f"✓ Data structure exported to '{filename}'")
            print(f"You can now share this file to get help with queries!")

        except Exception as e:
            print(f"Error exporting structure: {e}")

    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()

def main():
    print("Enhanced SQL Data Explorer")
    print("-" * 30)

    sql_file = input("Enter path to your SQL file: ").strip()

    if not os.path.exists(sql_file):
        print(f"File '{sql_file}' not found!")
        return

    explorer = SQLDataExplorer(sql_file)

    if not explorer.tables and not explorer.raw_data:
        print("No data found in the SQL file!")
        return

    try:
        explorer.interactive_mode()
    finally:
        explorer.close()

if __name__ == "__main__":
    main()
