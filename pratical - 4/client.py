import hashlib
import os
import socket

SERVER = ('192.168.137.175', 5000)    # IP address of the laptop that runs server.py
DOWNLOAD_DIR = 'downloads'      # downloaded files are saved here
CHUNK = 4096

HELP = '''Commands:
  list                  show the files on the server
  upload <filename>     send a file to the server
  download <filename>   get a file from the server
  text <message>        send a text message to the server
  messages              read the text messages stored on the server
  quit                  disconnect'''


def send_line(conn, text):
    conn.sendall(text.encode() + b'\n')


def read_reply(rfile):
    line = rfile.readline().decode(errors='ignore').strip()
    if not line:
        raise ConnectionError('server closed the connection')
    return line.split('|')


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
            os.remove(path)             # do not keep a half-downloaded file
        raise
    return sha.hexdigest()


def do_list(conn, rfile):
    send_line(conn, 'LIST')
    reply = read_reply(rfile)
    if reply[0] == 'LISTING':
        print('Files on server:')
        print(rfile.read(int(reply[1])).decode(errors='ignore'))
    else:
        print('Server:', reply[-1])


def do_text(conn, rfile, message):
    data = message.encode()
    send_line(conn, f'TEXT|{len(data)}')
    conn.sendall(data)
    print('Server:', read_reply(rfile)[-1])


def do_messages(conn, rfile):
    send_line(conn, 'MESSAGES')
    reply = read_reply(rfile)
    if reply[0] == 'MSGLIST':
        print('Messages on server:')
        print(rfile.read(int(reply[1])).decode(errors='ignore'))
    else:
        print('Server:', reply[-1])


def do_upload(conn, rfile, path):
    if not os.path.isfile(path):
        print('File not found on this computer:', path)
        return
    name = os.path.basename(path)
    if '|' in name:
        print('The file name cannot contain the | symbol')
        return
    send_line(conn, f'UPLOAD|{name}|{os.path.getsize(path)}|{file_hash(path)}')
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(CHUNK), b''):
            conn.sendall(chunk)
    print('Server:', read_reply(rfile)[-1])


def do_download(conn, rfile, name):
    send_line(conn, f'DOWNLOAD|{name}')
    reply = read_reply(rfile)
    if reply[0] != 'FILE':
        print('Server:', reply[-1])
        return
    size, expected_hash = int(reply[1]), reply[2]
    name = os.path.basename(name)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    path = os.path.join(DOWNLOAD_DIR, name)
    if receive_file(rfile, path, size) == expected_hash:
        print(f'Downloaded {name} ({size} bytes), checksum OK -> saved in {DOWNLOAD_DIR}')
    else:
        os.remove(path)
        print('Checksum mismatch, the downloaded file was discarded')


def main():
    conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    conn.settimeout(5)                  # do not wait forever if the server cannot be reached
    try:
        conn.connect(SERVER)
    except OSError:                     # includes ConnectionRefusedError and timeout
        print(f'Could not connect to {SERVER[0]}:{SERVER[1]}. Is the server running?')
        return
    conn.settimeout(None)               # back to normal blocking mode for the transfers
    rfile = conn.makefile('rb')
    print(f'Connected to server {SERVER[0]}:{SERVER[1]}')
    print(HELP)

    try:
        while True:
            line = input('client> ').strip()
            if not line:
                continue
            command, _, argument = line.partition(' ')
            command = command.lower()
            argument = argument.strip()

            if command == 'list':
                do_list(conn, rfile)
            elif command == 'upload' and argument:
                do_upload(conn, rfile, argument)
            elif command == 'download' and argument:
                do_download(conn, rfile, argument)
            elif command == 'text' and argument:
                do_text(conn, rfile, argument)
            elif command == 'messages':
                do_messages(conn, rfile)
            elif command == 'quit':
                send_line(conn, 'QUIT')
                print('Server:', read_reply(rfile)[-1])
                break
            else:
                print('Unknown command or missing argument. Use one of the commands shown above.')
    except (KeyboardInterrupt, EOFError):
        print()
        print('Ctrl+C pressed, disconnecting...')
    except ConnectionError:             # includes ConnectionResetError (WinError 10054)
        print('Connection lost: the server stopped or the network failed.')
    finally:
        rfile.close()
        conn.close()
        print('Client closed.')


if __name__ == '__main__':
    main()
