#!/usr/bin/env python3
import ctypes,os
lib=ctypes.CDLL('/usr/lib/aarch64-linux-gnu/libdrm.so.2')
class Conn(ctypes.Structure):
 _fields_=[('connector_id',ctypes.c_int),('encoder_id',ctypes.c_int),('connector_type',ctypes.c_int),('connector_type_id',ctypes.c_uint32),('connection',ctypes.c_int),('mmWidth',ctypes.c_uint32),('mmHeight',ctypes.c_uint32),('subpixel',ctypes.c_int),('count_modes',ctypes.c_int),('modes',ctypes.c_void_p),('count_props',ctypes.c_int),('props',ctypes.POINTER(ctypes.c_uint32)),('prop_values',ctypes.POINTER(ctypes.c_uint64)),('count_encoders',ctypes.c_int),('encoders',ctypes.POINTER(ctypes.c_uint32))]
class Prop(ctypes.Structure):
 _fields_=[('prop_id',ctypes.c_uint32),('flags',ctypes.c_uint32),('name',ctypes.c_char_p),('count_values',ctypes.c_int),('values',ctypes.POINTER(ctypes.c_uint64)),('count_enums',ctypes.c_int),('enums',ctypes.c_void_p),('count_blobs',ctypes.c_int),('blob_ids',ctypes.POINTER(ctypes.c_uint32))]
lib.drmModeGetConnector.argtypes=[ctypes.c_int,ctypes.c_uint32];lib.drmModeGetConnector.restype=ctypes.POINTER(Conn)
lib.drmModeGetProperty.argtypes=[ctypes.c_int,ctypes.c_uint32];lib.drmModeGetProperty.restype=ctypes.POINTER(Prop)
lib.drmModeFreeConnector.argtypes=[ctypes.POINTER(Conn)];lib.drmModeFreeProperty.argtypes=[ctypes.POINTER(Prop)]
fd=os.open('/dev/dri/card1',os.O_RDWR);c=lib.drmModeGetConnector(fd,38);print('PTR',bool(c));
if not c: raise SystemExit(1)
x=c.contents;print('WB',x.connector_id,x.connector_type,x.connector_type_id,'encoder',x.encoder_id,'props',x.count_props)
for i in range(x.count_props):
 p=lib.drmModeGetProperty(fd,x.props[i]);
 if p: print(x.props[i],p.contents.name.decode(),x.prop_values[i]);lib.drmModeFreeProperty(p)
lib.drmModeFreeConnector(c);os.close(fd)
