import json
import socket
import struct
import sys
import hashlib
import os
import urllib.parse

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
        dict: The parsed torrent info {
            "tracker_url": str,
            "length": int,
            "info_hash": bytes,
            "piece_length": int,
            "piece_hashes": list of bytes
        }
    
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
    

    ip_address_list = []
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
        ip_address_list.append((ip_address, port))

    return {
        "tracker_url": announce_url,
        "info_hash": file_info["info_hash"],
        "peers": ip_address_list,
        "status": "success",
        "info_dict": file_info
    }

    # print("file Info :" ,  file_info)
    # print(f"Getting torrent info from tracker: {tracker_url} for info hash: {info_hash}")
    # return {
    #     "tracker_url": tracker_url,
    #     "info_hash": info_hash,
    #     "status": "success",
    # }

#1
# def download_piece(sock, piece_index, piece_hash, piece_length):
#     """
#     Downloads and verifies a single piece from a connected peer.
#     """
#     # 1. Send an 'interested' message
#     #    Length=1, ID=2. Full message: 0000 0001 02
#     interested_message = b'\x00\x00\x00\x01\x02' # Interested message format: 4-byte length + 1-byte ID
#     sock.sendall(interested_message)

#     # This buffer will store all data we receive from the peer
#     buffer = b''
#     # We will keep track of the downloaded data for the piece
#     downloaded_piece_data = b''

#     # First, wait to be unchoked
#     have_we_been_unchoked = False
#     # 2. Wait for an 'unchoke' message
#     #    Loop until we receive the unchoke message (ID=1)
#     while True:
        
#         response = sock.recv(4096) # Receive data from the peer , chunk of data
#         message_id = response[4] if len(response) > 4 else None
#         if message_id == 1:
#             print("Received 'unchoke'. Ready to request.")
#             break
    

#     # 3. Send a 'request' message for the entire piece
#     #    The payload is 12 bytes: index, begin, length
#     #    struct.pack formats data into bytes. '!I' is a 4-byte big-endian integer.
#     begin_offset = 0
#     payload = struct.pack('!III', piece_index, begin_offset, piece_length)
#     request_message = b'\x00\x00\x00\r\x06' + payload # Length=13, ID=6 the 6 is the ID for 'request'
#     sock.sendall(request_message)
    
#     # 4. Receive the 'piece' message
#     #    The response will be prefixed with its own length, so we need to parse it.
#     #    First, read the 4-byte length prefix.
#     response_length_prefix = sock.recv(4)
#     print(f"response_length_prefix : {response_length_prefix}" , file=sys.stderr)
#     response_length = struct.unpack('!I', response_length_prefix)[0]

#     # Now, read the rest of the message
#     # 9 bytes for ID, index, begin + the block data
#     response_payload = sock.recv(response_length)

#     # 5. Parse the piece message and verify
#     message_id = response_payload[0]
#     if message_id == 7: # 7 is the ID for 'piece'
#         # Extract the block data from the message payload
#         # The data starts at byte 8 (1 for ID + 4 for index + 4 for begin)
#         block_data = response_payload[8:]
#         # Verify the hash of the downloaded data
#         calculated_hash = hashlib.sha1(block_data).digest()
#         if calculated_hash == piece_hash:
#             print(f"Piece {piece_index} downloaded and verified successfully!")
#             return block_data
#         else:
#             print(f"Hash mismatch for piece {piece_index}. Download failed.")
#             return None
#     else:
#         print(f"Unexpected message ID {message_id} received while downloading piece {piece_index}.")
#         return None


#3
# def download_piece(sock, piece_index, piece_hash, piece_length):
#     """
#     Downloads and verifies a single piece from a connected peer using a robust buffer.
#     """
#     print(f"Requesting piece {piece_index}...")

#     BLOCK_SIZE = 16384 # 16 KiB

#     # 1. Send 'interested' message
#     interested_message = b'\x00\x00\x00\x01\x02'
#     sock.sendall(interested_message)

#     # This buffer will store all data we receive from the peer
#     buffer = b''
#     # 2. Loop to receive messages until we get the full piece
#     # We will keep track of the downloaded data for the piece
#     downloaded_piece_data = b''
#     # First, wait to be unchoked
#     have_we_been_unchoked = False

#     while not have_we_been_unchoked:
#         data = sock.recv(4096)
#         if not data: return None # Connection closed
#         buffer += data
#         while len(buffer) >= 5:
#             msg_len = struct.unpack('!I', buffer[:4])[0]
#             if len(buffer) < 4 + msg_len : break

#             message_id = buffer[4]
#             buffer = buffer[4 + msg_len:] # Consume message

#             if message_id == 1 : #unchoke
#                 print("Received 'unchoke'. Ready to request blocks.")
#                 have_we_been_unchoked = True
#                 break
#         if have_we_been_unchoked: break # Exit outer loop once unchoked

        

#     downloaded_data = b''
#     offset = 0
#     while len(downloaded_data) < piece_length:
#         # Calculate the size of the block we need to request
#         # Read from the socket and add to our buffer

#         block_size = min(BLOCK_SIZE, piece_length - len(downloaded_data))
#         # Send the request for the next block
#         payload = struct.pack('!III', piece_index, offset, block_size)
#         request_message = b'\x00\x00\x00\r\x06' + payload
#         sock.sendall(request_message)

#         # Now, wait for the corresponding 'piece' message
#         piece_message_received = False
#         while not piece_message_received:
#             # Read from the socket into our existing buffer
#             data = sock.recv(4096)
#             if not data: return None # Connection closed
#             buffer += data


#             # Process any complete messages in the buffer
#             while len(buffer) >= 4:
#                 msg_len = struct.unpack('!I', buffer[:4])[0]
#                 if len(buffer) < 4 + msg_len: break

#                 message_id = buffer[4] if msg_len > 0 else None
#                 payload = buffer[5 : 4 + msg_len]
                
#                 # Consume the message from the buffer
#                 buffer = buffer[4 + msg_len:]

#                 if message_id == 7: # This is the 'piece' message we're waiting for
#                     # The payload contains index, offset, and the data
#                     received_index = struct.unpack('!I', payload[:4])[0]
#                     received_offset = struct.unpack('!I', payload[4:8])[0]
#                     block_data = payload[8:]

#                     if received_index == piece_index and received_offset == offset:
#                         downloaded_data += block_data
#                         offset += len(block_data)
#                         print(f"Received block for piece {piece_index} at offset {received_offset}. Total: {len(downloaded_data)}/{piece_length}")
#                         piece_message_received = True
#                         break # Exit the inner message-processing loop to request the next block
                    
#             if piece_message_received:
#                 break # Exit the receive loop
#     # --- Final verification is the same ---
#     if len(downloaded_data) == piece_length:
#         calculated_hash = hashlib.sha1(downloaded_data).digest()
#         if calculated_hash == piece_hash:
#             print(f"Piece {piece_index} downloaded and verified successfully!")
#             return downloaded_data
#         else:
#             print("Hash mismatch for piece {piece_index}. Download failed.")
#             return None
    
#     print(f"Download incomplete for piece {piece_index}. Expected {piece_length}, got {len(downloaded_data)}")
#     return None


#     #     try:
#     #         data = sock.recv(4096)
#     #         if not data:
#     #             print("Connection closed by peer.")
#     #             break
#     #         buffer += data
#     #     except socket.timeout:
#     #         print("Socket timed out.")
#     #         break

#     #     # Process all complete messages in the buffer
#     #     while len(buffer) >= 4: # A message must at least have a length prefix
#     #         msg_len = struct.unpack('!I', buffer[:4])[0]
            
#     #         # If the buffer doesn't contain the full message yet, wait for more data
#     #         if len(buffer) < 4 + msg_len:
#     #             break

#     #         # We have a full message, let's parse it
#     #         message_id = buffer[4] if msg_len > 0 else None
#     #         payload = buffer[5 : 4 + msg_len]

#     #         # Remove the processed message from the front of the buffer
#     #         buffer = buffer[4 + msg_len:]

#     #         # Handle the message based on its ID
#     #         if message_id == 1: # unchoke
#     #             print("Received 'unchoke'. Ready to request.")
#     #             have_we_been_unchoked = True
#     #             # Now that we're unchoked, we can send our request
#     #             begin_offset = 0
#     #             payload = struct.pack('!III', piece_index, begin_offset, piece_length)
#     #             request_message = b'\x00\x00\x00\r\x06' + payload
#     #             sock.sendall(request_message)

#     #         elif message_id == 7 and have_we_been_unchoked: # piece
#     #             # The piece message payload starts with index and begin offset
#     #             # The actual data block is after these 8 bytes.
#     #             block_data = payload[8:]
#     #             downloaded_piece_data += block_data
#     #             print(f"Received block for piece {piece_index}. Total downloaded: {len(downloaded_piece_data)}")

#     # # After the loop, verify the complete piece
#     # if len(downloaded_piece_data) == piece_length:
#     #     calculated_hash = hashlib.sha1(downloaded_piece_data).digest()
#     #     if calculated_hash == piece_hash:
#     #         print(f"Piece {piece_index} downloaded and verified successfully!")
#     #         return downloaded_piece_data
#     #     else:
#     #         print(f"Hash mismatch for piece {piece_index}. Download failed.")
#     #         return None
#     # else:
#     #     print(f"Download incomplete for piece {piece_index}. Expected {piece_length}, got {len(downloaded_piece_data)}")
#     #     return None

BLOCK_SIZE = 16384
#4
# def download_piece(sock, piece_index, piece_hash, piece_length):
#     print(f"Starting download for piece {piece_index}...")

#     # --- State variables for this download ---
#     am_i_choked = True
#     downloaded_data = b''
#     buffer = b''

#     # Start by sending 'interested'
#     sock.sendall(b'\x00\x00\x00\x01\x02')
#     # print(f"sock.recv : {sock.recv(4096)}")

#     try_more_time = 0
#     while len(downloaded_data) < piece_length:
#         # If we are not choked, and we haven't requested the next block yet, send a request.
#         # This logic is now inside the main loop.
#         if not am_i_choked:
#             offset = len(downloaded_data)
#             block_size = min(BLOCK_SIZE, piece_length - offset)
#             # print(f"block size : {block_size}")
            
#             if block_size > 0:
#                 payload = struct.pack('!III', piece_index, offset, block_size)
#                 request_message = b'\x00\x00\x00\r\x06' + payload
#                 # print(f"6request_message : {request_message}" , file=sys.stderr)
#                 sock.sendall(request_message)
#                 # print(f"sock.recv : {sock.recv(4096)}")

#         # Now, read from the socket and process any messages in our buffer
#         try:
#             data = sock.recv(4096)
#             if not data:
#                 # print("Connection closed by peer.")
#                 if try_more_time > 3 :
#                     print("Connection closed by peer.")
#                     break
#             buffer += data
#         except socket.timeout:
#             print("Socket timed out, peer is unresponsive.")
#             break

#         # Process all complete messages in the buffer
#         while len(buffer) >= 4:
#             msg_len = struct.unpack('!I', buffer[:4])[0]
#             if len(buffer) < 4 + msg_len:
#                 # print(f"Not enough data for the full message yet , bugger len :{len(buffer)}")
#                 break # Not enough data for the full message yet

#             message_id = buffer[4] if msg_len > 0 else None
#             payload = buffer[5 : 4 + msg_len]
#             buffer = buffer[4 + msg_len:] # Consume the message

#             if message_id == 0: # choke
#                 print("Received 'choke'. Pausing requests.")
#                 am_i_choked = True
#             elif message_id == 1: # unchoke
#                 print("Received 'unchoke'. Resuming requests.")
#                 am_i_choked = False
#             elif message_id == 5: # bitfield
#                 print("Received 'bitfield' message. Ignoring for now.")
#             elif message_id == 7: # piece
#                 block_data = payload[8:]
#                 downloaded_data += block_data
#                 print(f"Received block for the piece {piece_index}. Total downloaded: {len(downloaded_data)}/{piece_length}")
#             # Other message IDs can be ignored for now

#     # --- Final verification ---
#     if len(downloaded_data) == piece_length:
#         calculated_hash = hashlib.sha1(downloaded_data).digest()
#         if calculated_hash == piece_hash:
#             print(f"Piece {piece_index} downloaded and verified successfully!")
#             return downloaded_data
#         else:
#             print(f"Hash mismatch for piece {piece_index}. Download failed.")
#             return None
    
#     print(f"Download incomplete for piece {piece_index}.")
#     return None

#
# A standard block size for requests
BLOCK_SIZE = 16384
# How many block requests to keep "in flight" at once
PIPELINE_SIZE = 5

def download_piece(sock, piece_index, piece_hash, piece_length):
    print(f"Starting pipelined download for piece {piece_index}... wiht piece_length : {piece_length}" )

    am_i_choked = True
    # Use a dictionary to store blocks, keyed by their offset. This handles out-of-order delivery.
    downloaded_blocks = {}
    requested_blocks = set() # Keep track of offsets we have requested
    next_block_offset = 0
    buffer = b''

    sock.sendall(b'\x00\x00\x00\x01\x02') # Send 'interested'

    while len(downloaded_blocks) * BLOCK_SIZE < piece_length:
        # First, try to send out new requests to fill the pipeline
        while len(requested_blocks) < PIPELINE_SIZE and not am_i_choked and next_block_offset < piece_length:
            block_size = min(BLOCK_SIZE, piece_length - next_block_offset)
            if block_size == 0:
                break
            
            payload = struct.pack('!III', piece_index, next_block_offset, block_size)
            request_message = b'\x00\x00\x00\r\x06' + payload
            sock.sendall(request_message)
            
            requested_blocks.add(next_block_offset)
            next_block_offset += block_size
        
        # Now, wait for data from the peer and process messages
        try:
            data = sock.recv(4096)
            if not data:
                print("Connection closed by peer.")
                break
            buffer += data
        except socket.timeout:
            print("Socket timed out.")
            break

        while len(buffer) >= 4:
            msg_len = struct.unpack('!I', buffer[:4])[0]
            if len(buffer) < 4 + msg_len: break

            message_id = buffer[4] if msg_len > 0 else None
            payload = buffer[5 : 4 + msg_len]
            buffer = buffer[4 + msg_len:]

            if message_id == 1: # unchoke
                am_i_choked = False
            elif message_id == 7: # piece
                block_offset = struct.unpack('!I', payload[4:8])[0]
                block_data = payload[8:]
                downloaded_blocks[block_offset] = block_data
                if block_offset in requested_blocks:
                    requested_blocks.remove(block_offset)
                print(f"Received block for offset {block_offset}. Total blocks: {len(downloaded_blocks)}")

    # --- Final assembly and verification ---
    if len(downloaded_blocks) * BLOCK_SIZE >= piece_length:
        full_piece_data = b''.join(downloaded_blocks[offset] for offset in sorted(downloaded_blocks.keys()))
        full_piece_data = full_piece_data[:piece_length]
        
        calculated_hash = hashlib.sha1(full_piece_data).digest()
        if calculated_hash == piece_hash:
            print(f"Piece {piece_index} downloaded and verified successfully!")
            return full_piece_data
        else:
            print(f"Hash mismatch for piece {piece_index}.")
            return None
    
    print(f"Download incomplete for piece {piece_index}.")
    return None

def perform_handshake(sock, info_hash, our_peer_id):
    """Perform a handshake with the peer.
    Args:
        sock (socket.socket): The socket connected to the peer.
        info_hash (bytes): The info hash of the torrent.
        peer_id (bytes): The peer ID to use for the handshake.
    Returns:
        Returns the peer's ID if successful, otherwise None.
        bool: True if the handshake was successful, False otherwise.
    """
    # Create a socket and connect to the peer

    try:
        # 1. Establish TCP connection
        # The 'with' statement handles the try...finally for you
            # 2. Construct and send our handshake message
            # Handshake format: pstrlen + pstr + reserved + info_hash + peer_id
            handshake_message = (
                b'\x13' + # Length of the protocol string (19 bytes)
                b'BitTorrent protocol' + # Protocol string
                b'\x00\x00\x00\x00\x00\x00\x00\x00' + # Reserved bytes (8 bytes) for future use
                info_hash + # 20-byte info hash
                our_peer_id # 20-byte peer ID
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

            print(f"Peer ID: {response_peer_id.hex()}")
            return response_peer_id

    except ImportError:
        print("The 'socket' module is not available. Please ensure you are running this in an environment that supports sockets.", file=sys.stderr)
        return False

def has_piece(bitfield, piece_index):
    """
    Checks if a peer's bitfield indicates they have a specific piece.
    """
    byte_index = piece_index // 8
    bit_index = piece_index % 8
    
    if byte_index >= len(bitfield):
        return False
        
    # Check if the specific bit is set in the byte
    return (bitfield[byte_index] >> (7 - bit_index)) & 1

def download_torrent(output_file, torrent_file):
    # --- 1. INITIALIZATION ---
    print(f"Downloading {torrent_file} to {output_file}")
    
    # with open(torrent_file, "rb") as f:
    #     bencoded_data = f.read()
    
    # decoded_data = decode_bencode(bencoded_data)
    # info_dict = decoded_data[b'info']
    
    torrent_info_from_tracker = get_torrent_info_from_tracker(torrent_file) #

    if torrent_info_from_tracker is None:
        print("Failed to get torrent info from tracker.", file=sys.stderr)
        sys.exit(1)
        # Step 3: Extract Info Hash, Piece Length, Tracker URL, and Piece Hashes
    torrent_parsed_info = torrent_info_from_tracker["info_dict"]
    if torrent_parsed_info is None:
        print("Failed to parse torrent info from file.", file=sys.stderr)
        sys.exit(1)
#           
    # Get metadata
    total_length = torrent_parsed_info['length']
    piece_length = torrent_parsed_info["piece_length"]
    piece_hashes = torrent_parsed_info["piece_hashes"]
    info_hash = torrent_parsed_info["info_hash"]
    num_pieces = len(piece_hashes)
    our_peer_id = os.urandom(20)

    # total_length = info_dict[b'length']
    # piece_length = info_dict[b'piece length']
    # pieces_blob = info_dict[b'pieces']
    # piece_hashes = [pieces_blob[i : i + 20] for i in range(0, len(pieces_blob), 20)]
    # num_pieces = len(piece_hashes)
    # our_peer_id = b'-PY0001-123456789012'
    
    # Calculate Info Hash
    # bencoded_info = encode_bencode(info_dict)
    # info_hash = hashlib.sha1(bencoded_info).digest()

    # Get peer list from tracker
    peers = torrent_info_from_tracker["peers"]
    if not peers:  
        print("No peers found in the torrent info.", file=sys.stderr)
        sys.exit(1)
    

    # peers = get_peers(decoded_data, info_hash, our_peer_id)

    # --- 2. THE MAIN DOWNLOAD LOOP ---
    # Create a "work queue" of piece indices and a place to store downloaded data
    needed_pieces = list(range(num_pieces))
    downloaded_pieces = [None] * num_pieces
    
    # We will try to download pieces in order for simplicity
    for piece_index in range(num_pieces):
        print(f"Searching for a peer for piece {piece_index}...")
        
        # 3. Find a peer that has this piece
        for peer_ip, peer_port in peers:
            try:
                with socket.create_connection((peer_ip, peer_port), timeout=3) as sock:
                    # a. Handshake
                    remote_peer_id = perform_handshake(sock, info_hash, our_peer_id)
                    if not remote_peer_id: continue

                    # b. Wait for and parse the bitfield
                    # A real client would do this in the message loop, but we simplify
                    # by expecting it to be the first message.
                    buffer = sock.recv(4096)
                    message_id = buffer[4] if len(buffer) > 4 else None
                    if message_id == 5: # Bitfield
                        peer_bitfield = buffer[5:]
                        if has_piece(peer_bitfield, piece_index):
                            print(f"Peer {peer_ip} has piece {piece_index}. Starting download.")
                            
                            # c. Calculate the correct length for this piece
                            if piece_index == num_pieces - 1:
                                target_piece_length = total_length % piece_length or piece_length
                            else:
                                target_piece_length = piece_length
                            
                            # d. Download the piece
                            piece_data = download_piece(sock, piece_index, piece_hashes[piece_index], target_piece_length)
                            
                            if piece_data:
                                downloaded_pieces[piece_index] = piece_data
                                # Success! Break the peer loop and move to the next piece
                                break 
                            else:
                                print(f"Download from {peer_ip} failed. Trying next peer.")
                        else:
                            print(f"Peer {peer_ip} does not have piece {piece_index}. Trying next peer.")
                    else:
                        print("Peer did not send bitfield first. Trying next peer.")

            except (socket.timeout, ConnectionRefusedError, OSError) as e:
                print(f"Failed to connect to {peer_ip}:{peer_port}. Reason: {e}")
        
        if downloaded_pieces[piece_index] is None:
            print(f"Could not download piece {piece_index} from any peer.")
            return # Abort the whole download if one piece fails

    # --- 4. ASSEMBLE AND SAVE THE FILE ---
    print("All pieces downloaded. Assembling file...")
    full_file_data = b''.join(downloaded_pieces)

    with open(output_file, "wb") as f:
        f.write(full_file_data)
        
    print(f"File downloaded successfully to {output_file}.")














# Magnet Links 
#1 magnet_parse
def magnet_link_parse(magnet_link):
    """
    Args:
        magnet_link (str): The URL of the magnet_link
    Returns:
        dict: The torrent info from the parse linke.
    """

    magnet_link_dict = {}
    magnet_link_parts = magnet_link.split("&")
    for mlp in magnet_link_parts:
        k,v = mlp.split("=")
        magnet_link_dict[k] = v

    # Use the unquote() function to decode it
    magnet_link_dict['tr'] = urllib.parse.unquote(magnet_link_dict['tr'])
    magnet_link_dict["magnet:?xt"] = {
        "urn":magnet_link_dict["magnet:?xt"].split(":")[1],
        "info_hash":magnet_link_dict["magnet:?xt"].split(":")[2]
        }
    
    # print(magnet_link_dict)
    return magnet_link_dict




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
        
    elif command == "download_piece":
        if len(sys.argv) < 3:
            print("Usage: python main.py download_piece <peer_ip> <peer_port> <torrent_file_path> <piece_index>", file=sys.stderr)
            sys.exit(1)
        
        # Step 1: Parse Arguments
        # e.g., download_piece -o /tmp/test-piece sample.torrent 0
        output_file_path = sys.argv[3]
        torrent_file_path = sys.argv[4]
        piece_index = int(sys.argv[5])
        # piece_index = 12 
        #
        # Step 2: Parse Torrent Info
        torrent_info_from_tracker = get_torrent_info_from_tracker(torrent_file_path) # returen also the info_dict

        if torrent_info_from_tracker is None:
            print("Failed to get torrent info from tracker.", file=sys.stderr)
            sys.exit(1)
        # Step 3: Extract Info Hash, Piece Length, Tracker URL, and Piece Hashes
        torrent_parsed_info = torrent_info_from_tracker["info_dict"]
        if torrent_parsed_info is None:
            print("Failed to parse torrent info from file.", file=sys.stderr)
            sys.exit(1)
#           
        total_length = torrent_parsed_info['length']
        piece_length = torrent_parsed_info["piece_length"]
        piece_hashes = torrent_parsed_info["piece_hashes"]
        info_hash = torrent_parsed_info["info_hash"]


        print(piece_hashes)

        # --- The New Logic to Calculate the Correct Piece Size ---
        # 1. Calculate the total number of pieces in the torrent
        #    The formula (total_length + piece_length - 1) // piece_length is a common
        #    way to do integer ceiling division.
        num_pieces = len(piece_hashes)
        
        # 2. Check if the requested piece is the last one
        if piece_index == num_pieces - 1:
            # This is the last piece. We must calculate its special size.
            last_piece_length = total_length % piece_length
    
            # An edge case: if the file size is a perfect multiple of the piece size,
            # the remainder will be 0. In this case, the last piece is a full piece.
            if last_piece_length == 0:
                target_piece_length = piece_length
            else:
                target_piece_length = last_piece_length
            print(f"Target is the last piece. Calculated length: {target_piece_length}")
        else:
        # This is a normal, full-sized piece
            target_piece_length = piece_length

        # ... inside your peer connection loop ...
        
        peers = torrent_info_from_tracker["peers"]
        if not peers:  
            print("No peers found in the torrent info.", file=sys.stderr)
            sys.exit(1)

        # Step 4: Connect and Download from the first available peer
        target_peer = peers[0] # Let's just try the first peer
        peer_ip, peer_port = target_peer

        for p in peers:
            peer_ip, peer_port = p
            try:
                with socket.create_connection((peer_ip, peer_port) , timeout=15) as sock:
                    # Step 5: Perform Handshake
                    random_peer_id = os.urandom(20)
                    remote_peer_id = perform_handshake(sock, info_hash, random_peer_id)
                    if not remote_peer_id:
                        print(f"Handshake failed. with peer {peer_id}:{peer_port}", file=sys.stderr)
                        sys.exit(1)
                        return

                    # Get the specific piece hash and length for the requested piece
                    target_piece_hash = piece_hashes[piece_index]

                    # target_piece_length = piece_length # this must be calculated for the last piece 

                    # Download the piece
                    downloaded_data = download_piece(sock, piece_index, target_piece_hash, target_piece_length)

                    # Step 5: Save to File
                    if downloaded_data:
                        # 'wb' means "write binary" mode. This is crucial.
                        with open(output_file_path, "wb") as f:
                            f.write(downloaded_data)

                        # Step 6: Confirm and Exit
                        print(f"Piece {piece_index} downloaded to {output_file_path}.")
                        break
                    else: 
                        print(f"Failed to download piece from peer : {peer_ip}:{peer_port}")
                        continue
            except (socket.timeout, ConnectionRefusedError, OSError) as e:
                    print(f"Failed to connect to peer {peer_ip}:{peer_port}. Reason: {e}")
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
        
    
    elif command == "download":
        if len(sys.argv) < 3:
            print("Usage: python main.py download_piece <peer_ip> <peer_port> <torrent_file_path> <piece_index>", file=sys.stderr)
            sys.exit(1)
        
        # Step 1: Parse Arguments
        # e.g., download_piece -o /tmp/test-piece sample.torrent 0
        output_file_path = sys.argv[3]
        # print()
        torrent_file_path = sys.argv[4]
        download_torrent(output_file_path, torrent_file_path)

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
        with socket.create_connection((peer_ip, peer_port) , timeout=15) as sock:
            print(perform_handshake(sock, info_hash, peer_id))







    elif command == "magnet_parse":
        magnet_link = sys.argv[2]
        d = magnet_link_parse(magnet_link)
        print(f"Tracker URL: {d['tr']}" )
        print(f"Info Hash: {d['magnet:?xt']['info_hash']}")

    else:
        raise NotImplementedError(f"Unknown command {command}")


if __name__ == "__main__":
    main()
