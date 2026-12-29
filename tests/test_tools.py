"""Tests for the skill's plain-Python tools. Run from the repo root: python -m unittest discover tests

Tests that need the WeaponCore, CoreParts or wiki clones skip when they are missing.
"""
import contextlib, io, json, os, re, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'scripts'), os.path.join(ROOT, 'tools')]
import build_wc_cache, check_skill, check_wc_sync, cs_schema, how  # noqa: E402
from wc_sources import WorkshopCopy, find_sources, installed_update_time  # noqa: E402

SOURCES = find_sources(None, None)
HAVE_CLONES = (SOURCES.weaponcore / '.git').exists() and (SOURCES.coreparts / '.git').exists()


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(textwrap.dedent(text))
    return p


def run_script(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding='utf-8', cwd=ROOT)


SKILL = """\
---
name: test-skill
description: >-
  {desc}
---

# Test

See `references/a.md`, "Alpha".
"""


class CheckSkill(unittest.TestCase):
    def run_check(self, desc='Short description.', ref='## Alpha\n\nText.\n', extra=None, folder='test-skill'):
        with tempfile.TemporaryDirectory() as tmp:
            d = os.path.join(tmp, folder)  # the skill's name must match its folder
            write(d, 'SKILL.md', SKILL.format(desc=desc))
            write(d, 'references/a.md', '# A\n\n' + ref)
            for rel, text in (extra or {}).items():
                write(d, rel, text)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = check_skill.main(['--root', d])
            check_skill.sections.__defaults__[0].clear()
            return code, out.getvalue()

    def test_clean_skill_passes(self):
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_long_description(self):
        code, out = self.run_check(desc='word ' * 300)
        self.assertEqual(code, 1)
        self.assertIn('description is', out)

    def test_missing_section(self):
        code, out = self.run_check(ref='## Beta\n\nText.\n')
        self.assertIn('section "Alpha" is not in references/a.md', out)

    def test_bold_lead_in_counts_as_section(self):
        code, out = self.run_check(ref='- **Alpha** [HARD]: text.\n')
        self.assertEqual(code, 0, out)

    def test_name_differs_from_folder(self):
        code, out = self.run_check(folder='test-skill-main')
        self.assertIn('differs from the folder', out)

    def test_missing_path(self):
        code, out = self.run_check(extra={'references/b.md': '# B\n\nUse `scripts/nothing.py`.\n'})
        self.assertIn('path scripts/nothing.py does not exist', out)

    def test_oversize_reference(self):
        code, out = self.run_check(extra={'references/big.md': '# Big\n\n' + 'x' * 21000 + '\n'})
        self.assertIn('references/big.md: about', out)

    def test_this_repo_passes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_skill.main(['--root', ROOT])
        check_skill.sections.__defaults__[0].clear()
        self.assertEqual(code, 0, out.getvalue())


class How(unittest.TestCase):
    def how(self, *words):
        r = run_script(os.path.join(ROOT, 'scripts', 'how.py'), *words)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_section_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(d, 'x.md', """\
                # Top

                ## Alpha
                a text
                ### Alpha one
                sub text
                ## Beta
                - **Bold rule** [HARD]: first line
                  continued line
                - next bullet
                """)
            secs = {title: body for _, title, body in how.sections(p)}
            self.assertIn('sub text', secs['Alpha'])
            self.assertNotIn('## Beta', secs['Alpha'])
            self.assertEqual(secs['Bold rule'], ['- **Bold rule** [HARD]: first line', '  continued line'])

    def test_finds_a_quirk_in_a_part(self):
        out = self.how('locked', 'smart', 'inverted')
        self.assertIn('references/quirks/targeting-pd-aiming.md', out)

    def test_output_fits_clines_cut(self):
        for word in ('damage', 'ammo', 'prediction'):
            self.assertLess(len(self.how(word)), 8000, word)


class Schema(unittest.TestCase):
    def test_fields_enums_and_commented_out(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(d, 'Structure.cs', """\
                namespace X {
                    public class Structure {
                        [ProtoContract] public struct WeaponDefinition {
                            [ProtoMember(1)] internal HardPointDef HardPoint;
                            [ProtoContract] public struct HardPointDef {
                                [ProtoMember(2)] internal float AimingTolerance;
                                // [ProtoMember(3)] internal bool MuzzleCheck;
                                public enum Prediction
                                {
                                    Off,
                                    Basic,
                                    Accurate = 5,
                                    Advanced,
                                }
                            }
                        }
                    }
                }
                """)
            schema = cs_schema.parse_schema(Path(p))
        hp = schema.types['WeaponDefinition.HardPointDef']
        self.assertEqual([(f.name, f.proto, f.commented_out) for f in hp.fields],
                         [('AimingTolerance', 2, False), ('MuzzleCheck', 3, True)])
        self.assertEqual(schema.types['WeaponDefinition.HardPointDef.Prediction'].enum_members,
                         [('Off', 0), ('Basic', 1), ('Accurate', 5), ('Advanced', 6)])
        self.assertEqual(schema.resolve('WeaponDefinition', 'HardPointDef'), 'WeaponDefinition.HardPointDef')


class BuildCache(unittest.TestCase):
    def test_notes_sections(self):
        with tempfile.TemporaryDirectory() as d:
            p = write(d, 'notes.txt', """\
                [fields]
                A.B :: field text
                [documented]
                # a comment line
                A.B :: wrong doc
                [api]
                Call :: api text
                """)
            notes = build_wc_cache.Notes.load(Path(p))
        self.assertEqual((notes.fields, notes.documented, notes.api),
                         ({'A.B': 'field text'}, {'A.B': 'wrong doc'}, {'Call': 'api text'}))

    def test_comment_at_joins_follow_on_lines(self):
        src = ['  Radius = 5, // first part', '  // second part', '  Depth = 1,']
        self.assertEqual(build_wc_cache.comment_at(src, 1), 'first part second part')
        self.assertEqual(build_wc_cache.comment_at(src, 3), '')

    def test_part_of_takes_the_longest_prefix(self):
        self.assertEqual(build_wc_cache.part_of('WeaponDefinition.AmmoDef.TrajectoryDef.ApproachDef.Conditions'),
                         'ammo-approach')
        self.assertEqual(build_wc_cache.part_of('WeaponDefinition.AmmoDef.TrajectoryDef.SmartsDef'), 'ammo-trajectory')
        self.assertEqual(build_wc_cache.part_of('WeaponDefinition'), 'weapon')
        with self.assertRaises(ValueError):
            build_wc_cache.part_of('SomethingNew')

    def test_every_cached_type_has_a_part(self):
        with open(os.path.join(ROOT, 'scripts', 'wc_definition_cache.json'), encoding='utf-8') as f:
            cache = json.load(f)
        for qname in cache['types']:
            build_wc_cache.part_of(qname)

    def test_doc_drift(self):
        def cache(comment, page):
            return {'metadata': {'wiki': {'pages': {'Page': page}}},
                    'types': {'T': {'fields': [{'name': 'F', 'comment': comment}]}}}
        self.assertEqual(build_wc_cache.doc_drift(cache('a', '1'), cache('b', '2')),
                         ['CoreParts comment changed: T.F', 'wiki page changed: Page'])
        self.assertEqual(build_wc_cache.doc_drift({'metadata': {}}, cache('b', '2')), [])

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_generated_files_are_current(self):
        r = run_script(os.path.join('scripts', 'build_wc_cache.py'), '--check')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class InstalledCopy(unittest.TestCase):
    def test_reports_only_real_code_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, installed = Path(tmp) / 'repo', Path(tmp) / 'installed'
            for name in ('Same.cs', 'Changed.cs'):
                write(repo, f'Data/Scripts/{name}', 'class A {}\n')
                write(installed, f'Data/Scripts/{name}', 'class A {}\n')
            for args in (['init', '-q'], ['add', '-A'],
                         ['-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'x'],
                         ['update-ref', 'refs/remotes/workshop/master', 'HEAD']):
                subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True)
            copy = WorkshopCopy(installed, 1797874234)
            (installed / 'Data/Scripts/Same.cs').write_bytes(b'class A {}\r\n')
            self.assertIn('same code', check_wc_sync.compare_installed(repo, copy)[0])
            (installed / 'Data/Scripts/Changed.cs').write_bytes(b'class B {}\n')
            lines = check_wc_sync.compare_installed(repo, copy)
            self.assertIn('differs from fork head', lines[0])
            self.assertIn('2026-12-21 17:30 UTC', lines[0])
            self.assertEqual(lines[1:], ['  Data/Scripts/Changed.cs'])

    def test_age_warning(self):
        self.assertEqual(check_wc_sync.age_report(200, 200), [])
        self.assertEqual(check_wc_sync.age_report(0, 200), [])
        self.assertIn('older than the latest upload', check_wc_sync.age_report(100, 200)[0])

    def test_reads_steams_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(installed_update_time(Path(tmp)), 0)
            write(tmp, 'appworkshop_244850.acf', """\
                "WorkshopItemsInstalled"
                {
                    "111" { "size" "5" "timeupdated" "42" }
                    "3154371364"
                    {
                        "size"  "9"
                        "timeupdated"  "1797874234"
                    }
                }
                """)
            self.assertEqual(installed_update_time(Path(tmp)), 1797874234)


class DocsVsSource(unittest.TestCase):
    VERDICTS = ('agrees', 'comment wrong', 'wiki wrong', 'both wrong', 'undocumented')

    def test_index_counts_match_the_rows(self):
        index = Path(ROOT, 'references', 'docs-vs-source.md').read_text(encoding='utf-8')
        for stem in ('weapon', 'ammo'):
            rows = [line for line in Path(ROOT, 'references', 'docs-vs-source', f'{stem}.md')
                    .read_text(encoding='utf-8').splitlines() if line.startswith('| `')]
            verdicts = [row.rstrip(' |').rsplit('|', 1)[1].strip() for row in rows]
            self.assertTrue(set(verdicts) <= set(self.VERDICTS), verdicts)
            counts = [len(rows)] + [verdicts.count(v) for v in self.VERDICTS]
            line = next(x for x in index.splitlines() if f'(docs-vs-source/{stem}.md)' in x and x.startswith('|'))
            self.assertEqual([int(n) for n in re.findall(r'\|\s*(\d+)', line)], counts, stem)

    def test_documented_notes_name_wrong_rows(self):
        notes = build_wc_cache.Notes.load(Path(ROOT, 'scripts', 'wc_field_notes.txt'))
        rows = ''.join(Path(ROOT, 'references', 'docs-vs-source', f'{s}.md').read_text(encoding='utf-8')
                       for s in ('weapon', 'ammo'))
        for key in notes.documented:
            name = key.rsplit('.', 1)[1]
            self.assertIn(name if name not in ('ModelForwards', 'ModelUp') else 'ModelRelativeTo', rows, key)


class Audit(unittest.TestCase):
    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_template_trips_the_known_checks(self):
        import audit_coreparts
        audit = audit_coreparts.run(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', SOURCES.weaponcore)
        codes = {f.code for f in audit.findings}
        self.assertIn('coverage', codes)
        self.assertTrue(any(f.level == 'ERROR' for f in audit.findings), codes)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_slaved_part_before_lead_part(self):
        import audit_coreparts, shutil
        slaved = """\
            namespace Scripts {
                partial class Parts {
                    WeaponDefinition Slaved { get { var w = Weapon75; w.HardPoint.PartName = "Slaved";
                        w.HardPoint.Ai.TrackTargets = false; w.HardPoint.Ai.PrimaryTracking = false; return w; } }
                }
            }
            """
        master = "namespace Scripts { partial class Parts { internal Parts() { PartDefinitions(%s); } } }\n"
        cases = {'Slaved, Weapon75': True, 'Weapon75, Slaved': False}
        for order, flagged in cases.items():
            with self.subTest(order=order), tempfile.TemporaryDirectory() as tmp:
                mod = Path(tmp) / 'CoreParts'
                shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
                write(str(mod), 'Slaved.cs', slaved)
                (mod / 'MasterConfig.cs').write_text(master % order, encoding='utf-8')
                audit = audit_coreparts.run(mod, SOURCES.weaponcore)
                codes = {f.code for f in audit.findings}
                self.assertEqual('slaved-before-lead' in codes, flagged, codes)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_fixed_gun_against_projectiles(self):
        import audit_coreparts, shutil
        gun = """\
            namespace Scripts {
                partial class Parts {
                    WeaponDefinition Gun { get { var w = Weapon75; w.HardPoint.PartName = "Gun";
                        w.HardPoint.HardWare.MinAzimuth = 0; w.HardPoint.HardWare.MaxAzimuth = 0;
                        w.HardPoint.HardWare.MinElevation = 0; w.HardPoint.HardWare.MaxElevation = 0;
                        w.HardPoint.Other.AllowNoTargetFiring = %s; w.Ammos = new[] { AmmoType1 }; return w; } }
                }
            }
            """
        for player_fired in (True, False):
            with self.subTest(player_fired=player_fired), tempfile.TemporaryDirectory() as tmp:
                mod = Path(tmp) / 'CoreParts'
                shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
                write(str(mod), 'Gun.cs', gun % str(player_fired).lower())
                audit = audit_coreparts.run(mod, SOURCES.weaponcore)
                flagged = any(f.code == 'fixed-pd-dumb' and f.where.endswith('Gun') for f in audit.findings)
                self.assertEqual(flagged, not player_fired)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_advanced_line_without_materials(self):
        import audit_coreparts
        cases = {
            'Enable = true, AdvLines = new[] { new AdvBillboardsDef.Line { Width = 1f, } },': True,
            'Enable = true, Billboards = new[] { new AdvBillboardsDef.Billboard { Materials = new string[] { }, } },': True,
            'Enable = true, AdvTrails = new[] { new AdvBillboardsDef.Trail { Materials = new[] { "WeaponLaser", }, } },': False,
            'Enable = true, AdvLines = new[] { new AdvBillboardsDef.Line { Materials = Ramp(10), } },': False,
            'Enable = false, AdvLines = new[] { new AdvBillboardsDef.Line { Width = 1f, } },': False,
        }
        for body, flagged in cases.items():
            with self.subTest(body=body):
                self.assertEqual('advline-no-material' in self.audit_extra_ammo(
                    'AmmoGraphics = new GraphicDef { AdvancedLines = new AdvBillboardsDef { %s }, },' % body), flagged)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_smoke_trail_that_stops_off_screen(self):
        for name, no_cull, trail, flagged in (('MissileSmoke', 'false', 'false', True), ('MissileSmoke', 'true', 'false', False),
                                              ('MissileSmoke', 'false', 'true', False), ('Rocket_Trail', 'false', 'false', True),
                                              ('Rocket_Trail', 'false', 'true', False), ('BulletGlow', 'false', 'false', False)):
            with self.subTest(name=name, no_cull=no_cull, trail=trail):
                codes = self.audit_extra_ammo(
                    'AmmoGraphics = new GraphicDef { Particles = new AmmoParticleDef { Ammo = new ParticleDef '
                    '{ Name = "%s", DisableCameraCulling = %s, }, }, Lines = new LineDef { Trail = new TrailDef { Enable = %s, }, }, },'
                    % (name, no_cull, trail))
                self.assertEqual('smoke-trail-culled' in codes, flagged)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_fragments_that_ignore_hit_only_arming(self):
        for arm_on_hit, ignore, count, flagged in (('true', 'true', 5, True), ('true', 'false', 5, False),
                                                   ('false', 'true', 5, False), ('true', 'true', 0, False)):
            with self.subTest(arm_on_hit=arm_on_hit, ignore=ignore, count=count):
                codes = self.audit_extra_ammo(
                    'AreaOfDamage = new AreaOfDamageDef { EndOfLife = new EndOfLifeDef { Enable = true, ArmOnlyOnHit = %s, }, },'
                    'Fragment = new FragmentDef { AmmoRound = "Extra", Fragments = %d, IgnoreArming = %s, },'
                    % (arm_on_hit, count, ignore))
                self.assertEqual('fragment-ignores-arming' in codes, flagged)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_same_effect_for_hit_and_blast(self):
        for hit, blast, no_visuals, flagged in (('Boom', 'Boom', 'false', True), ('Spark', 'Boom', 'false', False),
                                                ('Boom', 'Boom', 'true', False), ('', '', 'false', False)):
            with self.subTest(hit=hit, blast=blast, no_visuals=no_visuals):
                codes = self.audit_extra_ammo(
                    'AreaOfDamage = new AreaOfDamageDef { EndOfLife = new EndOfLifeDef { Enable = true, NoVisuals = %s, '
                    'CustomParticle = "%s", }, }, AmmoGraphics = new GraphicDef { Particles = new AmmoParticleDef '
                    '{ Hit = new ParticleDef { Name = "%s", }, }, },' % (no_visuals, blast, hit))
                self.assertEqual('double-blast' in codes, flagged)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_many_fragments_with_their_own_blast(self):
        import audit_coreparts, shutil
        gun = """\
            namespace Scripts {
                partial class Parts {
                    WeaponDefinition Gun { get { var w = Weapon75; w.HardPoint.PartName = "Gun"; w.Ammos = new[] { Shell, Shard }; return w; } }
                    AmmoDef Shell => new AmmoDef { AmmoRound = "Shell", Fragment = new FragmentDef { AmmoRound = "Shard", Fragments = %d, }, };
                    AmmoDef Shard => new AmmoDef { AmmoRound = "Shard", AreaOfDamage = new AreaOfDamageDef { EndOfLife = new EndOfLifeDef
                        { Enable = true, NoVisuals = %s, ArmOnlyOnHit = %s, CustomParticle = "Boom", }, }, };
                }
            }
            """
        for count, no_visuals, on_hit, flagged in ((30, 'false', 'false', True), (30, 'true', 'false', False),
                                                   (30, 'false', 'true', False), (3, 'false', 'false', False)):
            with self.subTest(count=count, no_visuals=no_visuals, on_hit=on_hit), tempfile.TemporaryDirectory() as tmp:
                mod = Path(tmp) / 'CoreParts'
                shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
                write(str(mod), 'Gun.cs', gun % (count, no_visuals, on_hit))
                audit = audit_coreparts.run(mod, SOURCES.weaponcore)
                self.assertEqual(any(f.code == 'fragment-blasts' for f in audit.findings), flagged)

    def audit_extra_ammo(self, body):
        """Audit the CoreParts template with one more ammo added; return the finding codes on that ammo."""
        import audit_coreparts, shutil
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp) / 'CoreParts'
            shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
            write(str(mod), 'Extra.cs', 'namespace Scripts { partial class Parts {\n'
                  'private AmmoDef Extra => new AmmoDef { AmmoRound = "Extra", %s };\n} }\n' % body)
            audit = audit_coreparts.run(mod, SOURCES.weaponcore)
            return {f.code for f in audit.findings if f.where.startswith('Extra.cs')}

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_definition_reached_through_a_method(self):
        import audit_coreparts, shutil
        shared = """\
            namespace Scripts {
                partial class Parts {
                    WeaponDefinition Listed => Build("Listed");
                    WeaponDefinition Shared => new WeaponDefinition { HardPoint = new HardPointDef { PartName = "Forgotten" } };
                    WeaponDefinition Forgotten => new WeaponDefinition { HardPoint = new HardPointDef { PartName = "Forgotten" } }; // Forgotten
                    WeaponDefinition Build(string name) {
                        WeaponDefinition local = new WeaponDefinition { HardPoint = new HardPointDef { PartName = name } };
                        local.Ammos = Shared.Ammos;
                        return local;
                    }
                }
            }
            """
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp) / 'CoreParts'
            shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
            write(str(mod), 'Shared.cs', shared)
            (mod / 'MasterConfig.cs').write_text(
                'namespace Scripts { partial class Parts { internal Parts() { PartDefinitions(Weapon75, Listed); } } }\n', encoding='utf-8')
            audit = audit_coreparts.run(mod, SOURCES.weaponcore)
        flagged = {f.where.split()[-1] for f in audit.findings if f.code == 'not-in-master' and f.where.startswith('Shared.cs')}
        self.assertEqual(flagged, {'Forgotten'})

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_drone_target_loss_only_below_90(self):
        import audit_coreparts, re, shutil
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp) / 'CoreParts'
            shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
            ammo = mod / 'Weapon75ammo.cs'
            src = ammo.read_text(encoding='utf-8').replace('Guidance = None, // Options:', 'Guidance = DroneAdvanced, // Options:', 1)
            for degrees, flagged in ((0, False), (45, True), (89, True), (90, False), (180, False)):
                with self.subTest(degrees=degrees):
                    text, changed = re.subn(r'TargetLossDegree = [\d.]+f?,', f'TargetLossDegree = {degrees},', src, count=1)
                    self.assertEqual(changed, 1)
                    ammo.write_text(text, encoding='utf-8')
                    codes = {f.code for f in audit_coreparts.run(mod, SOURCES.weaponcore).findings}
                    self.assertEqual('drone-target-loss' in codes, flagged)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_approach_model_turning(self):
        unread, sideways = 'model-turn-unread', 'bank-without-gravity'
        bank = 'AlternateModelForwardUp = true, ModelUp = ModelAcceleration, '
        cases = [
            (0, bank + 'ModelMaximumAngleToRotate = 0, ', {unread}),
            (0, bank + 'ModelRotateTime = 0, ', {unread}),
            (0, bank + 'ModelMaximumAngleToRotate = 30, ', {sideways}),
            (0, bank + 'ModelRotateTime = 60, ', {sideways}),
            (0.001, bank + 'ModelMaximumAngleToRotate = 30, ', set()),
            (0, bank + 'ModelMaximumAngleToRotate = BankRate, ', {sideways}),
            (0, 'AlternateModelForwardUp = true, ModelUp = ModelRelativeToGravity, ModelMaximumAngleToRotate = 120, ', set()),
            (0, 'AlternateModelForwardUp = false, ModelUp = ModelAcceleration, ', set()),
        ]
        for gravity, stage, expected in cases:
            with self.subTest(gravity=gravity, stage=stage):
                codes = self.audit_extra_ammo('Trajectory = new TrajectoryDef { GravityMultiplier = %sf, Approaches = new[] '
                                              '{ new ApproachDef { %s} } }' % (gravity, stage))
                self.assertEqual(codes & {unread, sideways}, expected)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_smart_steering_settings(self):
        import audit_coreparts, re, shutil
        cases = {
            (0, 1, 0, 0): set(),
            (90, 0, 0, 0): {'advanced-launch-flip'},
            (90, 0, 80, 0): set(),
            (90, 0, 0, 15): set(),
            (90, 0.5, 80, 0): {'lateral-thrust-unread'},
            (0, 0.5, 0, 15): {'lateral-thrust-unread'},
            (0, 0.5, 0, 0): set(),
        }
        for (limit, lateral, min_turn, dps), expected in cases.items():
            with self.subTest(limit=limit, lateral=lateral, min_turn=min_turn, dps=dps), tempfile.TemporaryDirectory() as tmp:
                mod = Path(tmp) / 'CoreParts'
                shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
                ammo = mod / 'Weapon75ammo.cs'
                src = ammo.read_text(encoding='utf-8')
                src = src.replace('Guidance = None, // Options:', 'Guidance = Smart, // Options:', 1)
                src = re.sub(r'SteeringLimit = 0,', f'SteeringLimit = {limit},', src, count=1)
                src = re.sub(r'MaxLateralThrust = 0,', f'MaxLateralThrust = {lateral},', src, count=1)
                src = re.sub(r'MinTurnSpeed = 0,', f'MinTurnSpeed = {min_turn},', src, count=1)
                src = re.sub(r'DegreesPerSecLimit = [\d.]+,', f'DegreesPerSecLimit = {dps},', src, count=1)
                ammo.write_text(src, encoding='utf-8')
                audit = audit_coreparts.run(mod, SOURCES.weaponcore)
                codes = {f.code for f in audit.findings} & {'advanced-launch-flip', 'lateral-thrust-unread'}
                self.assertEqual(codes, expected)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_rate_of_fire_on_whole_ticks(self):
        import audit_coreparts, re, shutil
        cases = {1500: '1,800', 1000: '1,200', 2000: '3,600', 7200: '3,600', 700: '720', 320: '327', 71: '72',
                 514: None, 327: None, 900: None, 3600: None, 0: None}
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp) / 'CoreParts'
            shutil.copytree(SOURCES.coreparts / 'Data' / 'Scripts' / 'CoreParts', mod)
            weapon = mod / 'Weapon75Part.cs'
            src = weapon.read_text(encoding='utf-8')
            for written, fired in cases.items():
                with self.subTest(written=written):
                    text, changed = re.subn(r'RateOfFire = \d+,', f'RateOfFire = {written},', src, count=1)
                    self.assertEqual(changed, 1)
                    weapon.write_text(text, encoding='utf-8')
                    audit = audit_coreparts.run(mod, SOURCES.weaponcore)
                    found = [f.text for f in audit.findings if f.code == 'rate-whole-ticks']
                    self.assertEqual([f'fires {fired} a minute' in t for t in found], [True] if fired else [])
            weapon.write_text(src, encoding='utf-8')
            write(str(mod), 'Shared.cs', '''\
                namespace Scripts {
                    partial class Parts {
                        private LoadingDef Shared = new LoadingDef { RateOfFire = 1500, };
                    }
                }
                ''')
            audit = audit_coreparts.run(mod, SOURCES.weaponcore)
            shared = [f for f in audit.findings if f.code == 'rate-whole-ticks']
            self.assertEqual([(f.level, f.where.split()[-1]) for f in shared], [('WARN', 'Shared')])
            self.assertIn('Write 1800 (as it fires now) or 1200', shared[0].text)
            self.assertIn('BarrelSpinRate = 1500', shared[0].text)

    @unittest.skipUnless(HAVE_CLONES, 'needs the WeaponCore and CoreParts clones')
    def test_objects_assigned_in_copied_definitions(self):
        import audit_coreparts
        schema = cs_schema.parse_schema(SOURCES.weaponcore / 'Data/Scripts/CoreSystems/Definitions/CoreDefinitions.cs')
        assigned = {
            'new FragmentDef { AmmoRound = "Bomb, small", Fragments = 3, }': ('Fragments', '3'),
            'new[] { new MountPointDef { SubtypeId = "A", DurabilityMod = 0.5f, }, new MountPointDef { SubtypeId = "B", } }':
                ('SubtypeId', '"A"'),
        }
        for expr, (name, text) in assigned.items():
            with self.subTest(expr=expr):
                value = audit_coreparts.parse_assigned(expr, 12, schema, Path('Parts.cs'))
                first = value.items[0] if isinstance(value, cs_schema.ListNode) else value
                self.assertIsInstance(first, cs_schema.ObjNode)
                self.assertEqual(first.fields[name].text, text)
                self.assertEqual(first.fields[name].line, 12)
        self.assertEqual(audit_coreparts.parse_assigned('Base.Speed * 2', 1, schema, Path('Parts.cs')).text, 'Base.Speed * 2')


if __name__ == '__main__':
    unittest.main()
