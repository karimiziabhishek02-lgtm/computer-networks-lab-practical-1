import hashlib
import os
import socket
import threading
import time

HOST = '0.0.0.0'                # 0.0.0.0 = accept connections from other laptops
PORT = 5000
SHARED_DIR = 'shared_files'     # folder where the server keeps the shared files
CHUNK = 4096                    # file data is sent and read in 4 KB pieces

messages = []                   # text messages received from clients


def send_line(conn, text):
    conn.sendall(text.encode() + b'\n')


def file_hash(path):
    sha = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(CHUNK), b''):
            sha.update(chunk)
    return sha.hexdigest()


def receive_file(rfile, path, size):
    """Read exactly `size` bytes from the connection into a file. Returns the SHA-256 hash."""
    sha = hashlib.sha256()
    remaining = size
    try:
        with open(path, 'wb') as f:
            while remaining > 0:
                chunk = rfile.read(min(CHUNK, remaining))
                if not chunk:
                    raise ConnectionError('connection closed during transfer')
                f.write(chunk)
                sha.update(chunk)
                remaining -= len(chunk)
    except ConnectionError:
        if os.path.exists(path):
            os.remove(path)             # do not keep a half-received file
        raise
    return sha.hexdigest()


def send_file(conn, path):
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(CHUNK), b''):
            conn.sendall(chunk)


def handle_client(conn, addr):
    who = f'{addr[0]}:{addr[1]}'
    print(f'[SERVER] {who} connected')
    rfile = conn.makefile('rb')         # lets us read one line or exact number of bytes
    try:
        while True:
            line = rfile.readline().decode(errors='ignore').strip()
            if not line:
                break                   # empty read = client closed the connection
            parts = line.split('|')
            command = parts[0].upper()

            if command == 'LIST':
                names = sorted(n for n in os.listdir(SHARED_DIR) if not n.endswith('.part'))
                lines = [f'{n}  ({os.path.getsize(os.path.join(SHARED_DIR, n))} bytes)' for n in names]
                body = ('\n'.join(lines) or '(no files yet)').encode()
                send_line(conn, f'LISTING|{len(body)}')
                conn.sendall(body)

            elif command == 'TEXT' and len(parts) == 2:
                text = rfile.read(int(parts[1])).decode(errors='ignore')
                stamp = time.strftime('%H:%M:%S')
                messages.append(f'[{stamp}] {addr[0]}: {text}')     # keep it so other clients can read it
                print(f'[SERVER] Text from {who}: {text}')
                send_line(conn, 'MSG|Text message received')

            elif command == 'MESSAGES':
                body = ('\n'.join(messages) or '(no messages yet)').encode()
                send_line(conn, f'MSGLIST|{len(body)}')
                conn.sendall(body)

            elif command == 'UPLOAD' and len(parts) == 4:
                name = os.path.basename(parts[1])       # basename stops paths like ..\..\file
                size, sent_hash = int(parts[2]), parts[3]
                path = os.path.join(SHARED_DIR, name)
                temp = path + '.part'                   # save under a temporary name first
                if receive_file(rfile, temp, size) == sent_hash:
                    os.replace(temp, path)
                    print(f'[SERVER] Received {name} ({size} bytes) from {who}')
                    send_line(conn, f'MSG|{name} uploaded ({size} bytes), checksum OK')
                else:
                    os.remove(temp)
                    send_line(conn, 'ERROR|Checksum mismatch, file discarded')

            elif command == 'DOWNLOAD' and len(parts) == 2:
                name = os.path.basename(parts[1])
                path = os.path.join(SHARED_DIR, name)
                if os.path.isfile(path):
                    size = os.path.getsize(path)
                    send_line(conn, f'FILE|{size}|{file_hash(path)}')
                    send_file(conn, path)
                    print(f'[SERVER] Sent {name} ({size} bytes) to {who}')
                else:
                    send_line(conn, 'ERROR|File not found on server')

            elif command == 'QUIT':
                send_line(conn, 'MSG|Goodbye')
                break

            else:
                send_line(conn, 'ERROR|Unknown command')

    except ConnectionError:             # includes ConnectionResetError (WinError 10054)
        print(f'[SERVER] {who} disconnected suddenly')
    except ValueError:
        print(f'[SERVER] {who} sent a bad request')
    finally:
        rfile.close()
        conn.close()
        print(f'[SERVER] {who} disconnected')


def main():
    os.makedirs(SHARED_DIR, exist_ok=True)
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        server.bind((HOST, PORT))
    except OSError as error:
        print(f'Could not start the server on {HOST}:{PORT}')
        print(f'Reason: {error}')
        print('Check that HOST is exactly 0.0.0.0 and that no other server.py is still running.')
        return
    server.listen(5)
    server.settimeout(1.0)              # wake up every second so Ctrl+C works on Windows
    print(f'[SERVER] File server started on {HOST}:{PORT}')
    print(f'[SERVER] Shared folder: {os.path.abspath(SHARED_DIR)}')
    print('[SERVER] Press Ctrl+C to stop')

    try:
        while True:
            try:
                conn, addr = server.accept()
            except socket.timeout:
                continue                # nobody connected yet, loop again
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print()
        print('[SERVER] Ctrl+C pressed, shutting down...')
    finally:
        server.close()
        print('[SERVER] Server closed')


if __name__ == '__main__':
    main()
