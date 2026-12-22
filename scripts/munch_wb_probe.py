#!/usr/bin/env python3
"""Read-only probe of the MSM DRM writeback connector (card1).

The previous probe used the wrong client-cap number (4 is ASPECT_RATIO) and
declared drmModeProperty.name as a pointer instead of char[32], which caused
the segfault.  This version mirrors xf86drmMode.h for aarch64.
"""
import ctypes
import os
import sys

lib = ctypes.CDLL('/usr/lib/aarch64-linux-gnu/libdrm.so.2', use_errno=True)
DRM_CLIENT_CAP_ATOMIC = 3
DRM_CLIENT_CAP_WRITEBACK_CONNECTORS = 5
DRM_PROP_NAME_LEN = 32


class Res(ctypes.Structure):
    _fields_ = [
        ('count_fbs', ctypes.c_int),
        ('fbs', ctypes.POINTER(ctypes.c_uint32)),
        ('count_crtcs', ctypes.c_int),
        ('crtcs', ctypes.POINTER(ctypes.c_uint32)),
        ('count_connectors', ctypes.c_int),
        ('connectors', ctypes.POINTER(ctypes.c_uint32)),
        ('count_encoders', ctypes.c_int),
        ('encoders', ctypes.POINTER(ctypes.c_uint32)),
        ('min_width', ctypes.c_uint32),
        ('max_width', ctypes.c_uint32),
        ('min_height', ctypes.c_uint32),
        ('max_height', ctypes.c_uint32),
    ]


class ModeInfo(ctypes.Structure):
    _fields_ = [
        ('clock', ctypes.c_uint32),
        ('hdisplay', ctypes.c_uint16),
        ('hsync_start', ctypes.c_uint16),
        ('hsync_end', ctypes.c_uint16),
        ('htotal', ctypes.c_uint16),
        ('hskew', ctypes.c_uint16),
        ('vdisplay', ctypes.c_uint16),
        ('vsync_start', ctypes.c_uint16),
        ('vsync_end', ctypes.c_uint16),
        ('vtotal', ctypes.c_uint16),
        ('vscan', ctypes.c_uint16),
        ('vrefresh', ctypes.c_uint32),
        ('flags', ctypes.c_uint32),
        ('type', ctypes.c_uint32),
        ('name', ctypes.c_char * 32),
    ]


class Conn(ctypes.Structure):
    _fields_ = [
        ('connector_id', ctypes.c_uint32),
        ('encoder_id', ctypes.c_uint32),
        ('connector_type', ctypes.c_uint32),
        ('connector_type_id', ctypes.c_uint32),
        ('connection', ctypes.c_int),
        ('mmWidth', ctypes.c_uint32),
        ('mmHeight', ctypes.c_uint32),
        ('subpixel', ctypes.c_int),
        ('count_modes', ctypes.c_int),
        ('modes', ctypes.POINTER(ModeInfo)),
        ('count_props', ctypes.c_int),
        ('props', ctypes.POINTER(ctypes.c_uint32)),
        ('prop_values', ctypes.POINTER(ctypes.c_uint64)),
        ('count_encoders', ctypes.c_int),
        ('encoders', ctypes.POINTER(ctypes.c_uint32)),
    ]


class Prop(ctypes.Structure):
    _fields_ = [
        ('prop_id', ctypes.c_uint32),
        ('flags', ctypes.c_uint32),
        ('name', ctypes.c_char * DRM_PROP_NAME_LEN),
        ('count_values', ctypes.c_int),
        ('values', ctypes.POINTER(ctypes.c_uint64)),
        ('count_enums', ctypes.c_int),
        ('enums', ctypes.c_void_p),
        ('count_blobs', ctypes.c_int),
        ('blob_ids', ctypes.POINTER(ctypes.c_uint32)),
    ]


class Blob(ctypes.Structure):
    _fields_ = [('id', ctypes.c_uint32), ('length', ctypes.c_uint32), ('data', ctypes.c_void_p)]


lib.drmSetClientCap.argtypes = [ctypes.c_int, ctypes.c_uint64, ctypes.c_uint64]
lib.drmModeGetResources.argtypes = [ctypes.c_int]
lib.drmModeGetResources.restype = ctypes.POINTER(Res)
lib.drmModeFreeResources.argtypes = [ctypes.POINTER(Res)]
lib.drmModeGetConnector.argtypes = [ctypes.c_int, ctypes.c_uint32]
lib.drmModeGetConnector.restype = ctypes.POINTER(Conn)
lib.drmModeFreeConnector.argtypes = [ctypes.POINTER(Conn)]
lib.drmModeGetProperty.argtypes = [ctypes.c_int, ctypes.c_uint32]
lib.drmModeGetProperty.restype = ctypes.POINTER(Prop)
lib.drmModeFreeProperty.argtypes = [ctypes.POINTER(Prop)]
lib.drmModeGetPropertyBlob.argtypes = [ctypes.c_int, ctypes.c_uint32]
lib.drmModeGetPropertyBlob.restype = ctypes.POINTER(Blob)
lib.drmModeFreePropertyBlob.argtypes = [ctypes.POINTER(Blob)]
lib.drmModeGetEncoder.argtypes = [ctypes.c_int, ctypes.c_uint32]
lib.drmModeGetEncoder.restype = ctypes.c_void_p
lib.drmModeFreeEncoder.argtypes = [ctypes.c_void_p]
lib.drmModeGetCrtc.argtypes = [ctypes.c_int, ctypes.c_uint32]
lib.drmModeGetCrtc.restype = ctypes.c_void_p
lib.drmModeFreeCrtc.argtypes = [ctypes.c_void_p]
lib.drmModeGetPlaneResources.argtypes = [ctypes.c_int]
lib.drmModeGetPlaneResources.restype = ctypes.c_void_p
lib.drmModeFreePlaneResources.argtypes = [ctypes.c_void_p]


def u32_array(ptr, n):
    return [ptr[i] for i in range(n)] if ptr and n else []


def main():
    fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
    for cap in (DRM_CLIENT_CAP_ATOMIC, DRM_CLIENT_CAP_WRITEBACK_CONNECTORS):
        rc = lib.drmSetClientCap(fd, cap, 1)
        print(f'SET_CAP {cap} rc={rc}')
    r = lib.drmModeGetResources(fd)
    if not r:
        print('GetResources failed errno', ctypes.get_errno())
        return 1
    x = r.contents
    crtcs = u32_array(x.crtcs, x.count_crtcs)
    conns = u32_array(x.connectors, x.count_connectors)
    encs = u32_array(x.encoders, x.count_encoders)
    print('RANGE', x.min_width, x.max_width, x.min_height, x.max_height)
    print('CRTCS', crtcs)
    print('CONNECTORS', conns)
    print('ENCODERS', encs)
    print('FBS', u32_array(x.fbs, x.count_fbs))
    for cid in conns:
        c = lib.drmModeGetConnector(fd, cid)
        if not c:
            print('connector', cid, 'failed errno', ctypes.get_errno())
            continue
        y = c.contents
        print(f'CONNECTOR {cid} type={y.connector_type} type_id={y.connector_type_id} '
              f'connection={y.connection} encoder={y.encoder_id} '
              f'encoders={u32_array(y.encoders, y.count_encoders)} modes={y.count_modes}')
        for i in range(min(y.count_modes, 4)):
            m = y.modes[i]
            print('  MODE', m.name.decode(errors='replace'), m.hdisplay, m.vdisplay,
                  'clock', m.clock, 'refresh', m.vrefresh, 'flags', hex(m.flags))
        for i in range(y.count_props):
            p = lib.drmModeGetProperty(fd, y.props[i])
            if not p:
                print('  PROP', y.props[i], 'failed')
                continue
            q = p.contents
            name = q.name.decode(errors='replace')
            val = y.prop_values[i]
            print(f'  PROP {q.prop_id} {name} flags={q.flags:#x} val={val}')
            if name == 'WRITEBACK_PIXEL_FORMATS' and val:
                b = lib.drmModeGetPropertyBlob(fd, val)
                if b:
                    z = b.contents
                    raw = ctypes.string_at(z.data, z.length)
                    fmts = [int.from_bytes(raw[i:i + 4], 'little') for i in range(0, len(raw), 4)]
                    print('    FORMATS', [hex(v) for v in fmts])
                    lib.drmModeFreePropertyBlob(b)
            lib.drmModeFreeProperty(p)
        lib.drmModeFreeConnector(c)
    for eid in encs:
        e = lib.drmModeGetEncoder(fd, eid)
        if e:
            # drmModeEncoder: 4 u32 fields (encoder_id, encoder_type, crtc_id, possible_crtcs, possible_clones)
            vals = (ctypes.c_uint32 * 5).from_address(e)
            print('ENCODER', eid, list(vals))
            lib.drmModeFreeEncoder(e)
    lib.drmModeFreeResources(r)
    os.close(fd)
    return 0


if __name__ == '__main__':
    sys.exit(main())
