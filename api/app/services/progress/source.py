"""ZIP 分析：直接读条目，不将用户路径解压到磁盘，不执行代码。"""
import hashlib
import stat
import zipfile
import zlib
from pathlib import PurePosixPath

from app.services.progress.code_signals import inspect_code, notebook_code

DomainError = ValueError

MAX_UPLOAD = 50 * 1024 * 1024
MAX_EXPANDED = 200 * 1024 * 1024
MAX_FILES = 5000
FEATURE_VERSION = 'zip-static-v3'
SOURCE_SUFFIXES = {'.py', '.ipynb', '.js', '.ts', '.tsx', '.jsx', '.vue', '.java', '.go', '.rs', '.c', '.cpp', '.h', '.cs', '.sql', '.html', '.css', '.scss', '.sh'}
EXCLUDED = {'node_modules', 'vendor', 'dist', 'build', '.venv', 'venv', '__pycache__', 'coverage', '.git', '__macosx'}



def is_test_path(path):
    p=PurePosixPath(path.lower())
    return bool(set(p.parts) & {'test','tests','__tests__'}) or p.name in {'test.py','test.js','test.ts'} or p.name.startswith(('test_','smoke_')) or p.name.endswith(('_test.py','test.java')) or '.test.' in p.name or '.spec.' in p.name


def analyze_zip(path):
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_EXPANDED:
                raise DomainError('压缩包超过 5000 个条目或解压后 200 MB 限制')
            names = set()
            files = []
            for entry in entries:
                name = entry.filename.replace('\\', '/')
                parts = PurePosixPath(name).parts
                if not parts or len(name) > 512 or name.startswith('/') or '..' in parts or ':' in name or '\x00' in name:
                    raise DomainError('压缩包含不安全路径')
                name = PurePosixPath(name).as_posix()
                if stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
                    raise DomainError('不支持符号链接或加密 ZIP')
                if name in names:
                    raise DomainError('压缩包包含重复路径')
                names.add(name)
                if entry.is_dir() or EXCLUDED.intersection(part.lower() for part in parts):
                    continue
                if entry.file_size > 10 * 1024 * 1024 or entry.file_size > max(entry.compress_size, 1) * 500:
                    raise DomainError('单文件超过 10 MB 或压缩比过高')
                files.append((entry, name))
            if not files:
                raise DomainError('压缩包不包含可分析文件')
            # GitHub 导出的 project-main/ 包装层不影响关键路径特征。
            roots = {name.split('/')[0] for _, name in files}
            common_code_dirs = {'api', 'apis', 'routes', 'controllers', 'src', 'model', 'models', 'tests', 'test', 'docs', 'design', 'app'}
            strip_root = len(roots) == 1 and not roots.intersection(common_code_dirs) and all('/' in name for _, name in files)
            tree, manifest, eligible = [], {}, set()
            nonempty_configs = set()
            skipped = 0
            code_evidence, diagnostics = [], []
            model_paths = []
            for entry, name in files:
                name = name.split('/', 1)[1] if strip_root else name
                tree.append(name)
                deployment_file = PurePosixPath(name.lower()).name in {'dockerfile', 'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'}
                if PurePosixPath(name).suffix.lower() not in SOURCE_SUFFIXES and not deployment_file:
                    continue
                raw = archive.read(entry)
                try:
                    content = raw.decode('utf-8-sig')
                    if '\x00' in content:
                        raise UnicodeError()
                except UnicodeError:
                    skipped += 1
                    continue
                if deployment_file:
                    if any(line.strip() and not line.lstrip().startswith('#') for line in content.splitlines()):
                        nonempty_configs.add(name)
                    continue
                if name.lower().endswith('.ipynb'):
                    try:
                        content = notebook_code(content)
                    except (ValueError, TypeError, KeyError, RecursionError):
                        diagnostics.append({'path': name, 'issue': 'Notebook格式无效，未作为源码统计'})
                        continue
                if not content.strip():
                    continue
                signal = inspect_code(name, content)
                if signal['syntax_status'] in {'parse_error','incomplete'}:
                    diagnostics.append({'path':name,'issue':'Python语法未通过静态解析或片段不完整；未运行源码'})
                if not signal['has_implementation'] and signal['syntax_status'] not in {'parse_error', 'incomplete'}:
                    diagnostics.append({'path': name, 'issue': '仅有注释、导入或占位声明，未作为有效实现结构计分'})
                if signal['has_implementation'] and signal['syntax_status'] not in {'parse_error', 'incomplete'}:
                    eligible.add(name)
                if signal['ml_structure'] and name in eligible:
                    model_paths.append(name)
                if len(code_evidence) < 12:
                    code_evidence.append(signal)
                manifest[name] = {'lines': len(content.splitlines()), 'sha256': hashlib.sha256(raw).hexdigest()}
            lower = [p.lower() for p in tree]
            markers = {
                'api': any(set(PurePosixPath(p).parts) & {'api', 'apis', 'routes', 'controllers'} for p in lower),
                'model': any(set(PurePosixPath(p).parts) & {'model', 'models', 'algorithm', 'algorithms'} for p in lower),
                'test': any(is_test_path(p) for p in lower),
                'deploy': any(PurePosixPath(p).name in {'dockerfile', 'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'} for p in lower),
                'design': any(set(PurePosixPath(p).parts) & {'docs', 'design'} for p in lower),
            }
            predicates = {
                'api': lambda p: bool(set(PurePosixPath(p).parts) & {'api', 'apis', 'routes', 'controllers'}),
                'model': lambda p: bool(set(PurePosixPath(p).parts) & {'model', 'models', 'algorithm', 'algorithms'}),
                'test': is_test_path,
                'deploy': lambda p: PurePosixPath(p).name in {'dockerfile', 'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'},
                'design': lambda p: bool(set(PurePosixPath(p).parts) & {'docs', 'design'}),
            }
            marker_paths = {key: sorted(p for p in tree if predicate(p.lower()))[:20] for key, predicate in predicates.items()}
            for kind in ('api', 'model', 'test'):
                marker_paths[kind] = sorted(p for p in eligible if predicates[kind](p.lower()))[:20]
                markers[kind] = bool(marker_paths[kind])
            marker_paths['deploy'] = sorted(nonempty_configs)[:20]
            markers['deploy'] = bool(nonempty_configs)
            if model_paths:
                markers['model'] = True
                marker_paths['model'] = sorted(set(marker_paths['model'] + model_paths))[:20]
            marker_paths['source'] = sorted(eligible)[:20]
            return {'feature_version': FEATURE_VERSION, 'file_count': len(tree), 'source_files': len(manifest),
                    'analyzable_source_files': len(eligible),
                    'total_source_lines': sum(f['lines'] for f in manifest.values()),
                    'skipped_non_utf8_or_binary': skipped, 'code_evidence': code_evidence, 'diagnostics': diagnostics[:30],
                    'static_only': True, 'code_evidence_truncated': len(manifest) > len(code_evidence), 'markers': markers, 'marker_paths': marker_paths,
                    'tree': sorted(tree)[:400], 'tree_truncated': len(tree) > 400, 'manifest': manifest}
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, OSError, zlib.error, EOFError) as exc:
        raise DomainError('ZIP 损坏、压缩格式不支持或无法读取') from exc
