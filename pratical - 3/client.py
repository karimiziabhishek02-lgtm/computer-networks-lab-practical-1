import socket
import threading
import time

SERVER = ('127.0.0.1', 5000)
stop = threading.Event()


def receive(sock):
    """Runs in a separate thread and prints incoming messages."""
    while not stop.is_set():
        try:
            data, _ = sock.recvfrom(1024)
            print('\r' + data.decode() + '\n> ', end='', flush=True)
        except socket.timeout:
            continue
        except ConnectionResetError:
            # Windows error when the server is not running
            print('\r[!] Server not reachable. Type quit to exit.')
            time.sleep(2)
        except OSError:
            break


def main():
    name = input('Enter your player name: ').strip() or 'Player'

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(1.0)

    sock.sendto(f'JOIN {name}'.encode(), SERVER)

    t = threading.Thread(target=receive, args=(sock,), daemon=True)
    t.start()

    print('Type a message and press Enter. Type quit to exit.')
    print()
    try:
        while True:
            msg = input('> ').strip()
            if msg.lower() == 'quit':
                break
            if msg:
                try:
                    sock.sendto(msg.encode(), SERVER)
                except ConnectionResetError:
                    print('[!] Could not reach the server.')
    except (KeyboardInterrupt, EOFError):
        print('\nExiting...')
    finally:
        try:
            sock.sendto(b'LEAVE', SERVER)
        except OSError:
            pass
        stop.set()
        time.sleep(1.2)
        sock.close()
        print('Disconnected.')


if __name__ == '__main__':
    main()
