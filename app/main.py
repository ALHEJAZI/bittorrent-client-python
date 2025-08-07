import json
import socket
import struct
import sys
import hashlib

# import bencodepy #- available if you need it!
import requests #- available if you need it!





# ============# Helper function to make data JSON compatible.# ============
def make_json_compatible(data):
    """
    Recursively converts bytes in a data structure to strings,
    making it compatible for JSON serialization.
    """
    if isinstance(data, bytes):
        # Decode bytes to a string. Use 'latin-1' for safety as it can handle any byte value.
        return data.decode('latin-1')
    elif isinstance(data, dict):
        # Recursively process dictionary keys and values
        return {make_json_compatible(k): make_json_compatible(v) for k, v in data.items()}
    elif isinstance(data, list):
        # Recursively process list items
        return [make_json_compatible(item) for item in data]
    else:
        # Keep integers, floats, etc. as they are
        return data
    
# ======================

# Examples:
#
# - decode_bencode(b"5:hello") -> b"hello"
# - decode_bencode(b"10:hello12345") -> b"hello12345"
def decode_bencode(bencoded_value , index = 0):
    """Decode a bencoded value.
    Args:
        bencoded_value (bytes): The bencoded value to decode.
        index (int): The starting index for decoding.  
    Returns:
        The decoded value, which can be a string, integer, or list.
    Raises:
        ValueError: If the bencoded value is invalid.
    """
    if bencoded_value[index:index+1] == b"i":
        # This is a bencoded integer, e.g., "i42e"
        index += 1
        end_index = bencoded_value.index(b"e", index)
        integer_value = bencoded_value[index:end_index]
        try:
            return int(integer_value) , end_index + 1
        except ValueError:
            raise ValueError(f"Invalid integer value in bencoded data at index {index}")
    elif bencoded_value[index:index+1].isdigit():
        # This is a bencoded string, e.g., "5:hello"
        first_colon_index = bencoded_value.index(b":", index)
        length = int(bencoded_value[index:first_colon_index])
        start_index = first_colon_index + 1
        end_index = start_index + length
        if end_index > len(bencoded_value):
            raise ValueError(f"Invalid bencoded string length at index {index}")
        return bencoded_value[start_index:end_index], end_index
    elif bencoded_value[index:index+1] == b"l":
        # This is a bencoded list, e.g., "l5:hello5:worlde"
        index += 1
        result = []
        while bencoded_value[index:index+1] != b"e":
            item, index = decode_bencode(bencoded_value, index)
            result.append(item)
            
        return result, index + 1
    elif bencoded_value[index:index+1] == b"d":
        # This is a bencoded dictionary, e.g., "d3:foo3:bar3:baz3:quxe"
        index += 1
        result = {}
        while bencoded_value[index:index+1] != b"e":
            key, index = decode_bencode(bencoded_value, index)
            # if not isinstance(key, bytes):
            #     raise ValueError(f"Invalid bencoded dictionary key at index {index}")
            # print(f"key: {key}")  # Debugging output
            value, index = decode_bencode(bencoded_value, index)
            result[key] = value
        return result, index + 1
#

    # if chr(bencoded_value[0]).isdigit():
    #     first_colon_index = bencoded_value.find(b":")
    #     if first_colon_index == -1:
    #         raise ValueError("Invalid encoded value")
    #     return bencoded_value[first_colon_index+1:]
    # elif bencoded_value.startswith(b"i") and bencoded_value.endswith(b"e"):
    #     # This is a bencoded integer, e.g., "i42e"
    #     integer_value = bencoded_value[1:-1]
    #     try:
    #         return int(integer_value)
    #     except ValueError:
    #         raise ValueError("Invalid integer value in bencoded data")
    # elif bencoded_value.startswith(b"l") and bencoded_value.endswith(b"e"):
        
        # This is a bencoded list, e.g., "l5:hello5:worlde"
        # print(bencoded_value[1:-1])
        items = []
        # We will decode each item in the list
        # For simplicity, we assume that the items are strings or integers.
        if len(bencoded_value) < 3:
            return items  # Empty list case
        # current_item = decode_bencode(bencoded_value[1:-1])
        # if not isinstance(current_item, bytes):
            # raise ValueError("Invalid bencoded list format")
        # items.append(current_item)
        current_item = b""
        in_string = False
        for byte in bencoded_value[1:-1]:
            if byte == ord(b":"):
                if not in_string:
                    in_string = True
                else:
                    items.append(current_item)
                    current_item = b""
            elif byte == ord(b"i"):
                if not in_string:
                    in_string = True
                else:
                    raise ValueError("Invalid bencoded list format")
            elif byte == ord(b"e"):
                if in_string:
                    items.append(current_item)
                    current_item = b""
                    in_string = False
            else:
                current_item += bytes([byte])
        return items
    else:
        raise NotImplementedError(f"not implemented for this type of bencoded value at index {index}: {bencoded_value[index:index+10]}...")





# A function to bencode data, the inverse of your decoder
def encode_bencode(data):
    """Encode data into bencoded format.
    Args:
        data (str, int, bytes, list, dict): The data to encode.
    Returns:
        bytes: The bencoded data.
    Raises:
        TypeError: If the data type is not supported.   
    """
    if isinstance(data, int):
        return f"i{data}e".encode()
    elif isinstance(data, bytes):
        return f"{len(data)}:".encode() + data
    elif isinstance(data, list):
        encoded_list = b"".join([encode_bencode(item) for item in data])
        return b"l" + encoded_list + b"e"
    elif isinstance(data, dict):
        # Keys must be sorted! This is a critical rule.
        encoded_dict = b""
        for key in sorted(data.keys()):
            encoded_dict += encode_bencode(key)
            encoded_dict += encode_bencode(data[key])
        return b"d" + encoded_dict + b"e"
    else:
        raise TypeError(f"Unsupported type: {type(data)}")

def parse_torrent_info_from_file(torrent_file_path):
    """Parse the torrent info from a .torrent file.
    Args:
        torrent_file_path (str): The path to the .torrent file.
    Returns:
        dict: The parsed torrent info.
    """
    # Detials:
        # Torrent files contain raw bytes, not just text. Some of these bytes are not valid UTF-8 characters.
        # The bencoded data in torrent files is structured as a dictionary with an "info" key that contains the actual torrent metadata.
        # If you open the file in text mode ('r'), Python will try to interpret the bytes as text and will fail with a UnicodeDecodeError.
    # Detials:
        # The 'with' statement ensures the file is automatically closed even if errors occur.
        # The bencoded data is a binary format, so we read the file in binary mode ('rb').
    try:
        with open(torrent_file_path, "rb") as f:
                bencoded_data = f.read()
                
        # Decode the bencoded data
        decoded_data, _ = decode_bencode(bencoded_data)
        # Details:
            # to access the 'announce' key, you must use b'announce', not 'announce' cause the keys in bencoded dictionaries are bytes, not strings.
            # To print it as normal text, we must decode it from bytes to a string.
            # UTF-8 is the standard and safe choice for decoding.
        
        # info_dict = decoded_data[b'info']
        # print(f"Decoded Data: {decoded_data[b'announce']}", file=sys.stderr)

        # print(f"Decoded Data: {type(decoded_data)}", file=sys.stderr)
        # Extract the 'info' dictionary
        try:
            # pass
            info_dict = decoded_data[b'info']
        except KeyError:
            raise ValueError("The torrent file does not contain the 'info' key.")
        tracker_url = decoded_data[b'announce'].decode('utf-8')
        file_length = decoded_data[b'info'][b'length']
        # get the info hash
        # The info hash is a SHA-1 hash of the bencoded 'info' dictionary
        info_dict = decoded_data[b'info']
        bencoded_info = encode_bencode(info_dict)
        hash_object = hashlib.sha1(bencoded_info)
        #
        # piece_length = decoded_data
        piece_hashes = [(decoded_data[b'info'][b'pieces'])[i : i + 20] for i in range(0, len((decoded_data[b'info'][b'pieces'])), 20)]
        piece_hashes_str = ""
        for piece_hash in piece_hashes:
            piece_hashes_str += piece_hash.hex() + "\n"

        return {
            "tracker_url": tracker_url,
            "length": file_length,
            "info_hash": hash_object.digest(),
            "piece_length": decoded_data[b'info'][b'piece length'],
            "piece_hashes": piece_hashes,
        }
        # print(decoded_data)

    except (FileNotFoundError, ValueError) as e:
        print(f"Error reading or parsing the torrent file: {e}", file=sys.stderr)
        return None


def get_torrent_info_from_tracker(torrent_file_path):
    """Get torrent info from the tracker.
    Args:
        torrent_file_path (str): The URL of the .torrent file info.
    Returns:
        dict: The torrent info from the tracker.
    """
    file_info = parse_torrent_info_from_file(torrent_file_path)
    if file_info is None:
        print("Failed to parse torrent file.", file=sys.stderr)
        return None
    
    announce_url = file_info["tracker_url"]
    params  = {
        "info_hash": file_info["info_hash"],
        "peer_id": b"12345678901234567890",  # A 20-byte peer ID
        "port": 6881,  # Example port
        "uploaded": 0,
        "downloaded": 0,
        "left": file_info["length"],
        "compact": 1,  # Use compact mode 
    }

    try:
        # The requests library automatically URL-encodes the params
        response = requests.get(announce_url, params=params)
        response.raise_for_status() # Raise an exception for bad status codes
    except requests.RequestException as e:
        print(f"Error contacting tracker: {e}", file=sys.stderr)
        return None
    

    # Parse the bencoded response
    tracker_response = decode_bencode(response.content)
    print(f"Tracker Response: {make_json_compatible(tracker_response[0])}", file=sys.stderr)
    peers_blob = tracker_response[0][b'peers']
    # Each peer is 6 bytes: 4 for IP, 2 for port
    PEER_CHUNK_SIZE = 6
    for i in range(0, len(peers_blob), PEER_CHUNK_SIZE):
        chunk = peers_blob[i:i+PEER_CHUNK_SIZE]

        # Check if the chunk is the correct size
        if len(chunk) != PEER_CHUNK_SIZE:
            print(f"Invalid peer chunk size: {len(chunk)} at index {i}", file=sys.stderr)
            continue
        # Unpack the 6 bytes
        # != network byte order (big-endian)
        # 4s = 4-byte string for IP
        # H = 2-byte unsigned short for port
        ip_bytes, port = struct.unpack('!4sH', chunk)

        # Convert the 4-byte IP address to a standard string
        ip_address = socket.inet_ntoa(ip_bytes)

        print(f"{ip_address}:{port}")


    # print("file Info :" ,  file_info)
    # print(f"Getting torrent info from tracker: {tracker_url} for info hash: {info_hash}")
    # return {
    #     "tracker_url": tracker_url,
    #     "info_hash": info_hash,
    #     "status": "success",
    # }



def perform_handshake(peer_ip, peer_port, info_hash, peer_id):
    """Perform a handshake with the peer.
    Args:
        peer_ip (str): The IP address of the peer.
        peer_port (int): The port of the peer.
        info_hash (bytes): The info hash of the torrent.
        peer_id (bytes): The peer ID.
    Returns:
        Returns the peer's ID if successful, otherwise None.
        bool: True if the handshake was successful, False otherwise.
    """
    # Create a socket and connect to the peer

    try:
        # 1. Establish TCP connection
        # The 'with' statement handles the try...finally for you
        with socket.create_connection((peer_ip, peer_port), timeout=5) as sock:
            # 2. Construct and send our handshake message
            # Handshake format: pstrlen + pstr + reserved + info_hash + peer_id
            handshake_message = (
                b'\x13' + # Length of the protocol string (19 bytes)
                b'BitTorrent protocol' + # Protocol string
                b'\x00\x00\x00\x00\x00\x00\x00\x00' + # Reserved bytes (8 bytes) for future use
                info_hash + # 20-byte info hash
                peer_id # 20-byte peer ID
            )
            sock.sendall(handshake_message)
            # 3. Receive the peer's handshake response (must be 68 bytes)
            peer_response = sock.recv(68)
            if len(peer_response) < 68:
                print("Handshake response was too short.")
                return None
            
            # 4. Validate the response
            # The info_hash starts at byte 28 (1 + 19 + 8) and is 20 bytes long
            response_info_hash = peer_response[28:48]
            if response_info_hash != info_hash:
                print("Peer returned a different info_hash. Dropping connection.")
                return None  
            # The peer's ID is the last 20 bytes
            response_peer_id = peer_response[48:68]

            print(f"Handshake successful with peer {peer_ip}:{peer_port} - Peer ID: {response_peer_id.hex()}")
            return response_peer_id

    except ImportError:
        print("The 'socket' module is not available. Please ensure you are running this in an environment that supports sockets.", file=sys.stderr)
        return False


def main():
    if len(sys.argv) < 1:
        print("Usage: python main.py <command> [args]", file=sys.stderr)
        sys.exit(1)
    
    command = sys.argv[1]

    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    if command == "decode":
        bencoded_value= sys.argv[2].encode()
        # json.dumps() can't handle bytes, but bencoded "strings" need to be
        # bytestrings since they might contain non utf-8 characters.
        #
        # Let's convert them to strings for printing to the console.
        def bytes_to_str(data):
            if isinstance(data, bytes):
                return data.decode()
            raise TypeError(f"Type not serializable: {type(data)}")
        # Uncomment this block to pass the first stage
        print(json.dumps(make_json_compatible((decode_bencode(bencoded_value))[0]), default=bytes_to_str))
        # print(decode_bencode(bencoded_value)[0])
        
    elif command == "info":
        if len(sys.argv) < 3:
            print("Usage: python main.py info <torrent_file_path>", file=sys.stderr)
            sys.exit(1)
        torrent_file_path = sys.argv[2]
        torrent_info_from_file = parse_torrent_info_from_file(torrent_file_path)

        print(f"Tracker URL: {torrent_info_from_file['tracker_url']}")
        print(f"Length: {torrent_info_from_file['length']}")
        print(f"Info Hash: {torrent_info_from_file['info_hash'].hex()}")
        print(f"Piece Length: {torrent_info_from_file['piece_length']}")
        piece_hashes = torrent_info_from_file['piece_hashes']
        piece_hashes_str = ""
        for piece_hash in piece_hashes:
            piece_hashes_str += piece_hash.hex() + "\n"
        print(f"Piece Hashes:\n{piece_hashes_str}", end='')
        
    elif command == "peers":
        if len(sys.argv) < 3:
            print("Usage: python main.py peers <torrent_file_path>", file=sys.stderr)
            sys.exit(1)
        torrent_file_path = sys.argv[2]
        get_torrent_info_from_tracker(torrent_file_path)

    elif command == "handshake":
        if len(sys.argv) < 4:
            print("Usage: python main.py handshake <peer_ip> <peer_port>:<torrent_file_path>", file=sys.stderr)
            sys.exit(1)
        torrent_file_path = sys.argv[2]
        peer_info = sys.argv[3].split(":")
        if len(peer_info) != 2:
            print("Usage: python main.py handshake <peer_ip> <peer_port>:<torrent_file_path>", file=sys.stderr)
            sys.exit(1)
        peer_ip = peer_info[0]
        peer_port = int(peer_info[1])
        
        torrent_info = parse_torrent_info_from_file(torrent_file_path)
        if torrent_info is None:
            print("Failed to parse torrent file.", file=sys.stderr)
            sys.exit(1)

        info_hash = torrent_info["info_hash"]
        peer_id = b"12345678901234567890"  # Example peer ID, should be 20 bytes long

        print(perform_handshake(peer_ip, peer_port, info_hash, peer_id))
    else:
        raise NotImplementedError(f"Unknown command {command}")


if __name__ == "__main__":
    main()
