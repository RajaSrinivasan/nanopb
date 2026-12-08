'''Emit an Ada package that mirrors nanopb's generated C structs.

The records use Convention => C and the same field order as the .h file.
Layout is not guessed: the generated .pb.c exports sizeof/offsetof, and the
Ada package body checks 'Object_Size and component addresses against them.
'''

from __future__ import unicode_literals

import os
import re


class AdaUnsupported(Exception):
    '''The .proto uses a feature the pinned Ada profile does not represent.'''


# Ada 2012/2022 reserved words, compared case-insensitively.
ADA_KEYWORDS = set('''
abort abs abstract accept access aliased all and array at begin body case
constant declare delay delta digits do else elsif end entry exception exit
for function generic goto if in interface is limited loop mod new not null
of or others out overriding package parallel pragma private procedure
protected raise range record rem renames requeue return reverse select
separate some subtype synchronized tagged task terminate then type until
use when while with xor
'''.split())

SCALAR_TYPES = {
    'bool': 'Interfaces.C.Extensions.bool',
    'char': 'Interfaces.C.char',
    'int8_t': 'Interfaces.Integer_8',
    'int16_t': 'Interfaces.Integer_16',
    'int32_t': 'Interfaces.Integer_32',
    'int64_t': 'Interfaces.Integer_64',
    'uint8_t': 'Interfaces.Unsigned_8',
    'uint16_t': 'Interfaces.Unsigned_16',
    'uint32_t': 'Interfaces.Unsigned_32',
    'uint64_t': 'Interfaces.Unsigned_64',
    'float': 'Interfaces.C.C_float',
    'double': 'Interfaces.C.double',
    'pb_byte_t': 'Nanopb.Pb_Byte',
    'pb_size_t': 'Nanopb.Pb_Size',
}


def ada_ident(name):
    '''Turn a C identifier into an Ada identifier, preserving spelling.'''
    text = re.sub(r'[^A-Za-z0-9_]', '_', str(name))
    text = re.sub(r'_+', '_', text).strip('_')
    if not text or text[0].isdigit():
        text = 'N_' + text
    # A trailing underscore is illegal in Ada, so a keyword is suffixed with _Id.
    if text.lower() in ADA_KEYWORDS:
        text += '_Id'
    return text


def package_ident(stem):
    parts = [p for p in re.split(r'[^A-Za-z0-9]+', stem) if p]
    if not parts:
        parts = ['Proto']
    ident = '_'.join(p[0].upper() + p[1:] for p in parts)
    if ident.lower() in ADA_KEYWORDS:
        ident += '_Pkg'
    if not ident.lower().endswith('_pb'):
        ident += '_Pb'
    return ident


def package_name_for_file(filename):
    stem = os.path.splitext(os.path.basename(filename))[0]
    return package_ident(stem)


class CompList(list):
    '''A list of record components plus the Ada names already used in that record.'''
    def __init__(self, scope):
        super(CompList, self).__init__()
        self.scope = scope


class Scope(object):
    def __init__(self, what):
        self.what = what
        self.used = {}

    def reserve(self, ident, owner):
        key = ident.lower()
        if key in self.used and self.used[key] != owner:
            raise AdaUnsupported(
                "Ada identifier %s (%s) collides with %s in %s"
                % (ident, owner, self.used[key], self.what))
        self.used[key] = owner
        return ident

    def unique(self, base, owner):
        ident = ada_ident(base)
        if ident.lower() not in self.used:
            return self.reserve(ident, owner)
        n = 2
        while True:
            cand = ada_ident('%s_%d' % (base, n))
            if cand.lower() not in self.used:
                return self.reserve(cand, owner)
            n += 1

    def export_name(self, c_name, what):
        '''Name another file can recompute with ada_ident. Never add a suffix.'''
        ada = ada_ident(c_name)
        key = ada.lower()
        if key in self.used and self.used[key] != what:
            raise AdaUnsupported(
                "%s must be declared as %s so other Ada packages can name it, "
                "but that identifier is already used by %s. Rename the .proto type. "
                "Helper names (arrays, unions) may be suffixed; exported message and "
                "enum types are not."
                % (what, ada, self.used[key]))
        return self.reserve(ada, what)


class AdaArtifacts(object):
    def __init__(self, spec_name, body_name, spec, body, c_extra):
        self.spec_name = spec_name
        self.body_name = body_name
        self.spec = spec
        self.body = body
        self.c_extra = c_extra


def _gen():
    '''Return the nanopb_generator module that owns the live Globals.

    Running ``python3 nanopb_generator.py`` executes that file as __main__.
    Importing it again would create a second copy of the classes, so
    isinstance checks and Globals.naming_style would not match the parsed file.
    '''
    import sys
    main = sys.modules.get('__main__')
    main_file = getattr(main, '__file__', '') or ''
    if (main is not None and main_file.endswith('nanopb_generator.py')
            and hasattr(main, 'OneOf') and hasattr(main, 'Globals')):
        return main
    import nanopb_generator
    return nanopb_generator


def _fits(value, bits):
    # C enum storage for the default profile is a signed int.
    limit = 1 << (bits - 1)
    return -limit <= value < limit


def _enum_bits(enum):
    size = getattr(enum.options, 'enum_intsize', 0) or 0
    if size not in (0, 8, 16, 32, 64):
        raise AdaUnsupported(
            "enum %s has unsupported enum_intsize %s" % (enum.names, size))
    return 32 if size == 0 else int(size)


def _c_type_name(style, names):
    return str(style.type_name(names))


def _lookup(protofile, type_name):
    '''Find a message or enum by its C type name. Returns kind, obj, protofile-or-None.'''
    gen = _gen()
    style = gen.Globals.naming_style
    key = str(type_name)

    def is_msg(obj):
        return hasattr(obj, 'fields') and hasattr(obj, 'oneofs')

    def is_enum(obj):
        return hasattr(obj, 'values') and hasattr(obj, 'names')

    def match_msg(obj):
        return str(obj.name) == key or _c_type_name(style, obj.name) == key

    def match_enum(obj):
        return str(obj.names) == key or _c_type_name(style, obj.names) == key

    for msg in protofile.messages:
        if match_msg(msg):
            return 'message', msg, None
    for enum in protofile.enums:
        if match_enum(enum):
            return 'enum', enum, None

    seen = set()
    for dep in protofile.dependencies.values():
        ident = id(dep)
        if ident in seen:
            continue
        seen.add(ident)
        if is_msg(dep) and match_msg(dep):
            return 'message', dep, getattr(dep, 'protofile', None)
        if is_enum(dep) and match_enum(dep):
            return 'enum', dep, getattr(dep, 'protofile', None)
    return None, None, None


def _ada_type_ref(protofile, kind, obj, owner_file, local_names):
    gen = _gen()
    style = gen.Globals.naming_style
    if kind == 'message':
        c_name = _c_type_name(style, obj.name)
    else:
        c_name = _c_type_name(style, obj.names)
    ada = local_names.get(c_name, ada_ident(c_name))
    if owner_file is None or owner_file is protofile:
        return ada, None
    pkg = package_name_for_file(owner_file.fdesc.name)
    return '%s.%s' % (pkg, ada), pkg


class Emitter(object):
    def __init__(self, protofile):
        self.gen = _gen()
        self.style = self.gen.Globals.naming_style
        self.protofile = protofile
        self.pkg = package_name_for_file(protofile.fdesc.name)
        self.scope = Scope(self.pkg)
        self.scope.reserve(self.pkg, 'package')
        self.local_names = {}
        self.chunks = []
        self.pending = []
        self.constants = []
        self.descriptors = []
        self.checks = []
        self.withs = set()
        self.layout_notes = []
        self.enum_asserts = []
        self.pointer_messages = set()
        self.message_ada = {}

    def c_var(self, name):
        return self.style.var_name(str(name))

    def add_with_for_type(self, type_name):
        if type_name.startswith('Interfaces.C.Extensions'):
            self.withs.add('Interfaces.C.Extensions')
        elif type_name.startswith('Interfaces.C'):
            self.withs.add('Interfaces.C')
        elif type_name.startswith('Interfaces.'):
            self.withs.add('Interfaces')
        elif '.' in type_name and not type_name.startswith('Nanopb.'):
            self.withs.add(type_name.split('.', 1)[0])

    def reject_field(self, field, where):
        if isinstance(field, self.gen.ExtensionRange):
            raise AdaUnsupported(
                "%s uses an extension range; --ada-spec does not emit pb_extension_t pointers"
                % where)
        if getattr(field, 'allocation', None) == 'POINTER':
            raise AdaUnsupported(
                "%s uses FT_POINTER, which needs the heap; --ada-spec supports FT_STATIC and FT_CALLBACK"
                % where)
        if getattr(field, 'allocation', None) == 'CALLBACK':
            datatype = (getattr(field, 'callback_datatype', '') or '').strip()
            if datatype != 'pb_callback_t':
                raise AdaUnsupported(
                    "%s uses callback_datatype %r; --ada-spec only supports pb_callback_t"
                    % (where, datatype))

    def scalar_type(self, ctype, where):
        key = str(ctype)
        if key not in SCALAR_TYPES:
            raise AdaUnsupported(
                "%s has C type %s, which --ada-spec does not map" % (where, key))
        return SCALAR_TYPES[key]

    def named_array(self, base, count, element_type, owner):
        self.add_with_for_type(element_type)
        type_name = self.scope.unique(base + '_Array', owner)
        self.pending.append(
            '   type %s is array (0 .. %d) of %s\n'
            '     with Convention => C;'
            % (type_name, count - 1, element_type))
        if ('Field_Callback' in element_type or element_type == 'System.Address'
                or element_type in self.pointer_messages):
            self.pointer_messages.add(type_name)
        return type_name

    def value_type(self, field, where):
        '''Ada type of the value (not the has_/count prefix).'''
        pbtype = field.pbtype
        repeated = field.rules in ('REPEATED', 'FIXARRAY') and field.max_count
        if field.rules == 'ONEOF' and field.max_count and pbtype not in (
                'STRING', 'BYTES', 'FIXED_LENGTH_BYTES'):
            repeated = True

        if pbtype == 'STRING':
            if not field.max_size:
                raise AdaUnsupported(
                    "%s is a static string without max_size; set max_size or use FT_CALLBACK"
                    % where)
            item = 'Interfaces.C.char_array (0 .. %d)' % (field.max_size - 1)
            self.add_with_for_type('Interfaces.C.char')
            if repeated:
                sub = self.scope.unique(
                    '%s_%s_Chars' % (field.struct_name, field.name), where)
                self.pending.append('   subtype %s is %s;' % (sub, item))
                return self.named_array(
                    '%s_%s' % (field.struct_name, field.name),
                    field.max_count, sub, where)
            return item

        if pbtype == 'FIXED_LENGTH_BYTES':
            if not field.max_size:
                raise AdaUnsupported(
                    "%s is fixed-length bytes without max_size" % where)
            item = 'Nanopb.Byte_Array (0 .. %d)' % (field.max_size - 1)
            if repeated:
                sub = self.scope.unique(
                    '%s_%s_Bytes' % (field.struct_name, field.name), where)
                self.pending.append('   subtype %s is %s;' % (sub, item))
                return self.named_array(
                    '%s_%s' % (field.struct_name, field.name),
                    field.max_count, sub, where)
            return item

        if pbtype == 'BYTES':
            if not field.max_size:
                raise AdaUnsupported(
                    "%s is static bytes without max_size" % where)
            bytes_name = self.bytes_record(field)
            if repeated:
                return self.named_array(
                    '%s_%s' % (field.struct_name, field.name),
                    field.max_count, bytes_name, where)
            return bytes_name

        if pbtype in ('MESSAGE', 'MSG_W_CB'):
            found = _lookup(self.protofile, field.ctype)
            if found[0] != 'message':
                raise AdaUnsupported(
                    "%s refers to unknown message type %s" % (where, field.ctype))
            ref, pkg = _ada_type_ref(
                self.protofile, 'message', found[1], found[2], self.local_names)
            if pkg:
                self.withs.add(pkg)
            if repeated:
                return self.named_array(
                    '%s_%s' % (field.struct_name, field.name),
                    field.max_count, ref, where)
            return ref

        if pbtype in ('ENUM', 'UENUM'):
            found = _lookup(self.protofile, field.ctype)
            if found[0] != 'enum':
                raise AdaUnsupported(
                    "%s refers to unknown enum type %s" % (where, field.ctype))
            ref, pkg = _ada_type_ref(
                self.protofile, 'enum', found[1], found[2], self.local_names)
            if pkg:
                self.withs.add(pkg)
            if repeated:
                return self.named_array(
                    '%s_%s' % (field.struct_name, field.name),
                    field.max_count, ref, where)
            return ref

        base = self.scalar_type(field.ctype, where)
        if repeated:
            return self.named_array(
                '%s_%s' % (field.struct_name, field.name),
                field.max_count, base, where)
        return base

    def bytes_record(self, field):
        c_name = str(field.ctype)
        ada = ada_ident(c_name)
        if c_name in self.local_names:
            return self.local_names[c_name]
        ada = self.scope.unique(ada, 'bytes %s' % c_name)
        self.local_names[c_name] = ada
        self.pending.append(
            '   type %s is record\n'
            '      size : Nanopb.Pb_Size;\n'
            '      bytes : Nanopb.Byte_Array (0 .. %d);\n'
            '   end record\n'
            '     with Convention => C;'
            % (ada, field.max_size - 1))
        size_ada = self.scope.unique(ada + '_C_Size', 'sizeof %s' % c_name)
        off_ada = self.scope.unique(ada + '_C_Off_Bytes', 'offsetof %s.bytes' % c_name)
        self.constants.append(('%s_c_size' % c_name, 'sizeof(%s)' % c_name, size_ada))
        self.constants.append((
            '%s_c_off_bytes' % c_name, 'offsetof(%s, bytes)' % c_name, off_ada))
        self.checks.append(
            '      if %s\'Object_Size / System.Storage_Unit /= As_Nat (%s) then\n'
            '         raise Program_Error;\n'
            '      end if;'
            % (ada, size_ada))
        self.checks.append(
            '      declare\n'
            '         Bytes_Item : aliased %s;\n'
            '      begin\n'
            '         if Off (Bytes_Item\'Address, Bytes_Item.bytes\'Address) /= As_Nat (%s) then\n'
            '            raise Program_Error;\n'
            '         end if;\n'
            '      end;'
            % (ada, off_ada))
        self.layout_notes.append((c_name, 'stable'))
        return ada

    def add_component(self, comps, ada_name, c_path, type_name, owner):
        self.add_with_for_type(type_name)
        scope = comps.scope
        candidate = ada_ident(ada_name)
        # `unit : Unit` is illegal: Ada identifiers are case-insensitive, so the
        # component name hides the type before the record is complete.
        if (re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', type_name)
                and candidate.lower() == type_name.lower()):
            candidate = ada_ident(candidate + '_Value')
        name = scope.reserve(candidate, owner)
        pointer = (
            'Field_Callback' in type_name or type_name == 'System.Address'
            or type_name in self.pointer_messages)
        comps.append({
            'ada': name,
            'c_path': c_path,
            'type': type_name,
            'pointer': pointer,
        })

    def field_value_and_prefixes(self, field, where, comps):
        self.reject_field(field, where)
        c_name = self.c_var(field.name)
        if field.allocation == 'CALLBACK':
            self.add_component(comps, c_name, c_name, 'Nanopb.Field_Callback', where)
            return

        if field.pbtype == 'MSG_W_CB' and field.rules in ('OPTIONAL', 'REPEATED'):
            cb = 'cb_' + c_name
            self.add_component(comps, cb, cb, 'Nanopb.Field_Callback', where)

        if field.rules == 'OPTIONAL':
            has = 'has_' + c_name
            self.add_component(
                comps, has, has, 'Interfaces.C.Extensions.bool', where)
        elif field.rules == 'REPEATED':
            count = c_name + '_count'
            self.add_component(comps, count, count, 'Nanopb.Pb_Size', where)

        self.add_component(
            comps, c_name, c_name, self.value_type(field, where), where)

    def emit_enum(self, enum):
        if enum.packed:
            raise AdaUnsupported(
                "enum %s uses packed_enum; --ada-spec does not support packed enums"
                % enum.names)
        bits = _enum_bits(enum)
        c_name = _c_type_name(self.style, enum.names)
        ada = self.scope.export_name(c_name, 'enum %s' % c_name)
        self.local_names[c_name] = ada

        first_for_value = {}
        literals = []
        aliases = []
        lit_scope = Scope(ada)
        for c_ident, number in enum.values:
            if not _fits(number, bits):
                raise AdaUnsupported(
                    "enum %s value %s = %s does not fit in a %d-bit signed C enum"
                    % (c_name, c_ident, number, bits))
            if number in first_for_value:
                aliases.append((c_ident, first_for_value[number]))
                continue
            lit = lit_scope.unique(ada_ident(str(c_ident)), str(c_ident))
            # Literals are visible in the package.
            self.scope.reserve(lit, 'enum literal %s' % c_ident)
            first_for_value[number] = lit
            literals.append((lit, number))

        lines = ['   type %s is (' % ada]
        lines.append(',\n'.join('      %s' % lit for lit, _ in literals))
        lines.append('   )')
        lines.append('     with Convention => C;')
        rep = ',\n'.join('      %s => %d' % (lit, num) for lit, num in literals)
        lines.append('   for %s use (\n%s);' % (ada, rep))
        lines.append("   for %s'Size use %d;" % (ada, bits))
        for c_ident, canonical in aliases:
            alias = self.scope.unique(ada_ident(str(c_ident)), 'alias %s' % c_ident)
            lines.append('   %s : constant %s := %s;' % (alias, ada, canonical))
        self.chunks.append('\n'.join(lines))

        sym_ada = self.scope.unique(ada + '_C_Size', 'sizeof %s' % c_name)
        self.constants.append(('%s_c_size' % c_name, 'sizeof(%s)' % c_name, sym_ada))
        self.enum_asserts.append((c_name, bits // 8))
        self.checks.append(
            "      if %s'Object_Size / System.Storage_Unit /= As_Nat (%s) then\n"
            "         raise Program_Error;\n"
            "      end if;" % (ada, sym_ada))
        self.layout_notes.append((c_name, 'stable'))

    def emit_oneof(self, message, oneof, comps):
        where = 'message %s oneof %s' % (message.name, oneof.name)
        if oneof.packed if hasattr(oneof, 'packed') else False:
            raise AdaUnsupported('%s is packed' % where)
        c_union = self.c_var(oneof.name)
        if oneof.has_msg_cb:
            cb = 'cb_' + c_union
            self.add_component(comps, cb, cb, 'Nanopb.Field_Callback', where)
        which = 'which_' + c_union
        self.add_component(comps, which, which, 'Nanopb.Pb_Size', where)

        if not oneof.fields:
            raise AdaUnsupported('%s has no fields' % where)

        disc = self.scope.unique(
            '%s_%s_Disc' % (message.name, oneof.name), where)
        union = self.scope.unique(
            '%s_%s_Union' % (message.name, oneof.name), where)
        arms = []
        disc_scope = Scope(disc)
        for field in oneof.fields:
            arm_where = '%s field %s' % (where, field.name)
            self.reject_field(field, arm_where)
            # Oneof members are the value only; which_ selects the arm.
            # Callback arms are a pb_callback_t, not a sized string.
            if field.allocation == 'CALLBACK':
                arm_type = 'Nanopb.Field_Callback'
            else:
                saved_rules = field.rules
                field.rules = 'REQUIRED'
                try:
                    arm_type = self.value_type(field, arm_where)
                finally:
                    field.rules = saved_rules
            lit = disc_scope.unique(
                ada_ident('%s_%s' % (disc, self.c_var(field.name))), arm_where)
            member = ada_ident(self.c_var(field.name))
            arms.append((lit, member, arm_type))

        lines = ['   type %s is (' % disc]
        lines.append(',\n'.join('      %s' % lit for lit, _, _ in arms))
        lines.append('   );')
        lines.append('   type %s (Disc : %s := %s) is record' % (union, disc, arms[0][0]))
        lines.append('      case Disc is')
        for lit, member, arm_type in arms:
            self.add_with_for_type(arm_type)
            lines.append('         when %s =>' % lit)
            lines.append('            %s : %s;' % (member, arm_type))
        lines.append('      end case;')
        lines.append('   end record')
        lines.append('     with Unchecked_Union, Convention => C;')
        self.pending.append('\n'.join(lines))

        if oneof.anonymous:
            c_path = self.c_var(oneof.fields[0].name)
        else:
            c_path = c_union
        self.add_component(comps, c_union, c_path, union, where)

    def emit_message(self, message):
        if message.packed:
            raise AdaUnsupported(
                "message %s uses packed_struct; --ada-spec does not support packed structs "
                "(GNAT Pack is not GCC __attribute__((packed)), and the descriptor stores C offsets)"
                % message.name)
        c_name = _c_type_name(self.style, message.name)
        ada = self.scope.export_name(c_name, 'message %s' % c_name)
        self.local_names[c_name] = ada
        self.message_ada[c_name] = ada
        self.descriptors.append((
            self.scope.export_name(ada + '_Msg', 'descriptor %s' % c_name),
            '%s_msg' % c_name))

        comps = CompList(Scope(ada))
        if not message.fields:
            self.add_component(
                comps, 'dummy_field', 'dummy_field', 'Interfaces.C.char',
                'message %s' % c_name)
        else:
            for field in message.fields:
                if isinstance(field, self.gen.OneOf):
                    self.emit_oneof(message, field, comps)
                else:
                    self.field_value_and_prefixes(
                        field, 'message %s field %s' % (c_name, getattr(field, 'name', '?')),
                        comps)

        lines = ['   type %s is record' % ada]
        for comp in comps:
            lines.append('      %s : %s;' % (comp['ada'], comp['type']))
        lines.append('   end record')
        lines.append('     with Convention => C;')
        self.chunks.extend(self.pending)
        self.pending = []
        self.chunks.append('\n'.join(lines))

        pointer = any(c['pointer'] for c in comps)
        # A static submessage that itself contains a callback makes this message ABI-dependent.
        for comp in comps:
            element = comp['type']
            if element in self.pointer_messages:
                pointer = True
        if pointer:
            self.pointer_messages.add(ada)
            self.pointer_messages.add(c_name)
        klass = 'pointer' if pointer else 'stable'
        self.layout_notes.append((c_name, klass))

        size_ada = self.scope.unique(ada + '_C_Size', 'sizeof %s' % c_name)
        self.constants.append(('%s_c_size' % c_name, 'sizeof(%s)' % c_name, size_ada))
        self.checks.append(
            "      if %s'Object_Size / System.Storage_Unit /= As_Nat (%s) then\n"
            "         raise Program_Error;\n"
            "      end if;" % (ada, size_ada))

        off_checks = []
        for comp in comps:
            suffix = re.sub(r'[^A-Za-z0-9_]', '_', comp['c_path'])
            c_sym = '%s_c_off_%s' % (c_name, suffix)
            ada_sym = self.scope.unique(
                ada + '_C_Off_' + ada_ident(suffix), c_sym)
            self.constants.append((
                c_sym, 'offsetof(%s, %s)' % (c_name, comp['c_path']), ada_sym))
            off_checks.append(
                "         if Off (Layout_Item'Address, Layout_Item.%s'Address) /= As_Nat (%s) then\n"
                "            raise Program_Error;\n"
                "         end if;" % (comp['ada'], ada_sym))
        self.checks.append(
            '      declare\n'
            '         Layout_Item : aliased %s;\n'
            '      begin\n'
            '%s\n'
            '      end;' % (ada, '\n'.join(off_checks)))

    def emit_all(self):
        for enum in self.protofile.enums:
            self.emit_enum(enum)

        messages = list(self.protofile.messages)
        for message in messages:
            if self.gen.check_recursive_dependencies(message, messages):
                raise AdaUnsupported(
                    "message %s is recursive; --ada-spec embeds submessages by value "
                    "(use FT_CALLBACK for cycles)" % message.name)

        for message in self.gen.sort_dependencies(messages):
            self.emit_message(message)

    def render(self, spec_name, body_name):
        self.withs.add('Nanopb')
        self.withs.add('Interfaces.C')
        spec = []
        spec.append('--  Automatically generated by nanopb --ada-spec. Do not edit.')
        spec.append('--  Source proto: %s' % self.protofile.fdesc.name)
        spec.append('--')
        spec.append('--  Pinned C profile: 16-bit pb_size_t (PB_FIELD_32BIT unset),')
        spec.append('--  errmsg enabled, no PB_ENABLE_MALLOC, no PB_MESSAGE_NESTING_MAX,')
        spec.append('--  no PB_WITHOUT_64BIT, no packed_struct. FT_STATIC and')
        spec.append('--  FT_CALLBACK (pb_callback_t) are supported. FT_POINTER,')
        spec.append('--  packed_struct, packed_enum, extension ranges, and custom')
        spec.append('--  callback_datatype are rejected.')
        spec.append('--')
        spec.append('--  A submessage from another file is Package.Type. The package name')
        spec.append('--  comes from that .proto basename, and the type name is the C type')
        spec.append('--  with an Ada keyword suffix when required (type -> type_Id).')
        spec.append('--  Both files compute that name; a clash is an error, not a rename.')
        spec.append('--  which_<oneof> stores the protobuf tag, not an Ada discriminant.')
        spec.append('--  The Unchecked_Union discriminant is not part of the C layout.')
        spec.append('--  Elaboration compares \'Object_Size and component addresses')
        spec.append('--  with sizeof/offsetof from the generated .pb.c.')
        spec.append('')
        for unit in sorted(self.withs):
            spec.append('with %s;' % unit)
        spec.append('')
        spec.append('package %s is' % self.pkg)
        spec.append('   pragma Elaborate_Body;')
        spec.append('')
        if self.chunks:
            spec.append('   --  Types, in C dependency order')
            spec.append('')
        for chunk in self.chunks:
            spec.append(chunk)
            spec.append('')
        if self.descriptors:
            spec.append('   --  Message descriptors (C symbol <Type>_msg, not the <Type>_fields macro)')
            spec.append('')
            for ada_sym, c_sym in self.descriptors:
                spec.append('   %s : aliased constant Nanopb.Pb_Msgdesc' % ada_sym)
                spec.append('     with Import, Convention => C, External_Name => "%s";' % c_sym)
                spec.append('')
        if self.constants:
            spec.append('   --  sizeof/offsetof exported by the generated .pb.c')
            spec.append('')
            for _c_sym, _expr, ada_sym in self.constants:
                spec.append('   %s : constant Interfaces.C.size_t' % ada_sym)
                spec.append('     with Import, Convention => C, External_Name => "%s";'
                            % _c_sym)
                spec.append('')
        for c_name, klass in self.layout_notes:
            spec.append('   --  ada-layout-class %s %s' % (c_name, klass))
        spec.append('')
        spec.append('end %s;' % self.pkg)
        spec.append('')

        body = []
        body.append('--  Automatically generated by nanopb --ada-spec. Do not edit.')
        body.append('with System;')
        body.append('with System.Storage_Elements;')
        body.append('')
        body.append('package body %s is' % self.pkg)
        body.append('')
        body.append('   function As_Nat (Value : Interfaces.C.size_t) return Natural is')
        body.append('   begin')
        body.append('      return Natural (Value);')
        body.append('   end As_Nat;')
        body.append('')
        body.append('   function Off (Base, Comp : System.Address) return Natural is')
        body.append('      use System.Storage_Elements;')
        body.append('   begin')
        body.append('      return Natural (Comp - Base);')
        body.append('   end Off;')
        body.append('')
        body.append('   procedure Check_Layout is')
        body.append('   begin')
        if self.checks:
            body.extend(self.checks)
        else:
            body.append('      null;')
        body.append('   end Check_Layout;')
        body.append('')
        body.append('begin')
        body.append('   Check_Layout;')
        body.append('end %s;' % self.pkg)
        body.append('')

        c_lines = []
        c_lines.append('')
        c_lines.append('/* nanopb --ada-spec layout symbols. */')
        c_lines.append('#ifdef PB_FIELD_32BIT')
        c_lines.append('#error nanopb --ada-spec requires 16-bit pb_size_t; do not define PB_FIELD_32BIT')
        c_lines.append('#endif')
        c_lines.append('/* Enums are Ada Size clauses in bytes. arm-eabi-gcc defaults to')
        c_lines.append(' * -fshort-enums; compile this file with -fno-short-enums. */')
        for c_name, nbytes in self.enum_asserts:
            c_lines.append(
                '_Static_assert(sizeof(%s) == %d, "%s must be %d bytes; compile with -fno-short-enums");'
                % (c_name, nbytes, c_name, nbytes))
        for c_name, klass in self.layout_notes:
            c_lines.append('/* ada-layout-class %s %s */' % (c_name, klass))
        for c_sym, expr, _ada in self.constants:
            c_lines.append('const size_t %s = %s;' % (c_sym, expr))
        c_lines.append('')

        return AdaArtifacts(
            spec_name, body_name,
            '\n'.join(spec), '\n'.join(body), '\n'.join(c_lines))


def output_names(headername):
    directory = os.path.dirname(headername)
    base = os.path.basename(headername)
    if base.endswith('.h'):
        base = base[:-2]
    if base.endswith('.pb'):
        stem = base[:-3]
    else:
        stem = base
    pkg = package_ident(stem)
    # Prefer the proto file's own package name when the caller passes a header
    # derived from that proto. package_ident(stem) matches package_name_for_file
    # when the header basename without .pb equals the proto basename.
    file_stem = pkg.lower()
    spec = os.path.join(directory, file_stem + '.ads') if directory else file_stem + '.ads'
    body = os.path.join(directory, file_stem + '.adb') if directory else file_stem + '.adb'
    return spec, body


def generate(protofile, headername):
    '''Return AdaArtifacts for one parsed proto file.'''
    spec_name, body_name = output_names(headername)
    # Package name must match the file we were given AND the proto basename.
    # output_names uses the header stem; package_name_for_file uses the proto
    # basename. They match for normal nanopb output (sample.proto -> sample.pb.h
    # -> sample_pb.ads / package Sample_Pb).
    emitter = Emitter(protofile)
    expected = package_name_for_file(protofile.fdesc.name)
    if emitter.pkg != expected:
        emitter.pkg = expected
    emitter.emit_all()
    # If the header stem and the proto basename disagree, still name the package
    # after the proto so cross-file with-clauses agree, and name the file after
    # the package (GNAT default filenames).
    directory = os.path.dirname(headername)
    file_stem = emitter.pkg.lower()
    spec_name = os.path.join(directory, file_stem + '.ads') if directory else file_stem + '.ads'
    body_name = os.path.join(directory, file_stem + '.adb') if directory else file_stem + '.adb'
    return emitter.render(spec_name, body_name)
