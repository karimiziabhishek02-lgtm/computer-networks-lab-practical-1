import socket
import time

HOST = '127.0.0.1'
PORT = 5000

clients = {}   # address -> player name


def stamp():
    return time.strftime('%H:%M:%S')


def broadcast(sock, text, skip=None):
    """Send text to every joined player except 'skip'."""
    for addr in list(clients):
        if addr == skip:
            continue
        try:
            sock.sendto(text.encode(), addr)
        except OSError:
            clients.pop(addr, None)


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((HOST, PORT))
    sock.settimeout(1.0)   # lets Ctrl+C work on Windows
    print(f'[{stamp()}] UDP server running on {HOST}:{PORT}')
    print('Press Ctrl+C to stop.')
    print()

    try:
        while True:
            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except ConnectionResetError:
                # Windows raises this when a client's port has closed
                continue

            text = data.decode().strip()

            if text.startswith('JOIN '):
                name = text[5:].strip() or 'Player'
                clients[addr] = name
                print(f'[{stamp()}] {name} joined from {addr}')
                sock.sendto(f'Welcome {name}! Players online: {len(clients)}'.encode(), addr)
                broadcast(sock, f'*** {name} joined the game ***', skip=addr)

            elif text == 'LEAVE':
                name = clients.pop(addr, None)
                if name:
                    print(f'[{stamp()}] {name} left')
                    broadcast(sock, f'*** {name} left the game ***')

            elif addr in clients:
                name = clients[addr]
                print(f'[{stamp()}] {name}: {text}')
                broadcast(sock, f'[{stamp()}] {name}: {text}', skip=addr)

            else:
                sock.sendto(b'You have not joined. Restart the client.', addr)

    except KeyboardInterrupt:
        print(f'\n[{stamp()}] Server stopped by user.')
    finally:
        sock.close()


if __name__ == '__main__':
    main()
