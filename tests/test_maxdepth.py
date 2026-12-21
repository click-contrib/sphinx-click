import pickle
import sys
from types import ModuleType

import pytest
from docutils import nodes
from sphinx import addnodes as sphinx_nodes


@pytest.fixture(params=['click', 'asyncclick'])
def command_module(request, monkeypatch):
    backend = pytest.importorskip(request.param)
    module = ModuleType('maxdepth_commands')

    @backend.group('source')
    def cli():
        """Root documentation."""

    @cli.group()
    def admin():
        """Administration documentation."""

    @admin.command()
    @backend.option('--name', help='Name to create.')
    def create(name):
        """Create documentation."""

    @admin.group()
    def users():
        """Users documentation."""

    @users.command('list')
    def list_users():
        """List documentation."""

    @admin.command(hidden=True)
    def secret():
        """Hidden documentation."""

    @cli.command()
    def status():
        """Status documentation."""

    # Exercise registered names rather than the command object's name.
    cli.commands['manage'] = cli.commands.pop('admin')
    module.cli = cli
    module.admin = admin
    module.collection = backend.CommandCollection(name='bundle', sources=[cli])
    module.nested_collection = backend.CommandCollection(sources=[module.collection])
    module.wrapper = backend.Group()
    module.wrapper.add_command(module.collection, 'wrapped')
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return module


@pytest.fixture
def build(make_app, rootdir, command_module):
    def build(command='cli', options=''):
        srcdir = rootdir / 'maxdepth'
        (srcdir / 'index.rst').write_text(
            'Depth example\n=============\n\n'
            f'.. click:: maxdepth_commands:{command}\n'
            '   :prog: tool\n' + options,
            encoding='utf-8',
        )
        app = make_app('xml', srcdir=srcdir)
        app.build()
        content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())
        return app, content

    return build


@pytest.mark.parametrize('command', ['cli', 'collection', 'nested_collection'])
@pytest.mark.parametrize('depth', [None, 0, 1, 2, 3, 4])
def test_maxdepth(build, command, depth):
    options = '   :nested: full\n'
    if depth is not None:
        options += f'   :maxdepth: {depth}\n'
    app, content = build(command, options)
    assert not app._warning.getvalue()
    titles = [node.astext() for node in content.findall(nodes.title)]
    # Collection sources are presentation-only: they do not consume depth.
    expected = ['Depth example', 'tool']
    if command == 'nested_collection':
        expected.append('bundle')
    if command != 'cli':
        expected.append('source')
    expected.append('manage')
    if depth != 1:
        expected.extend(['create', 'users'])
        if depth != 2:
            expected.append('list')
    expected.append('status')
    assert titles == expected
    text = content.astext()
    assert 'Administration documentation.' in text
    assert 'Status documentation.' in text
    assert 'Hidden documentation.' not in text
    if depth == 1:
        assert 'Create documentation.' not in text
        assert 'Users documentation.' not in text
        assert 'Commands' not in text
    else:
        assert 'Create documentation.' in text
        assert '--name' in text
    # No short summaries should leak past the cutoff.
    assert not any(
        node.get('objtype') == 'object' for node in content.findall(sphinx_nodes.desc)
    )


@pytest.mark.parametrize('depth', [1, 2, 3])
def test_collection_below_root(build, depth):
    app, content = build('wrapper', f'   :nested: full\n   :maxdepth: {depth}\n')
    assert not app._warning.getvalue()
    expected = ['Depth example', 'tool', 'wrapped']
    if depth >= 2:
        expected.extend(['source', 'manage'])
        if depth == 3:
            expected.extend(['create', 'users'])
        expected.append('status')
    assert [node.astext() for node in content.findall(nodes.title)] == expected


@pytest.mark.parametrize('nested', [None, 'short', 'none'])
def test_maxdepth_does_not_enable_recursion(build, nested):
    options = '   :maxdepth: 1\n'
    if nested is not None:
        options += f'   :nested: {nested}\n'
    app, content = build(options=options)
    assert not app._warning.getvalue()
    assert [node.astext() for node in content.findall(nodes.title)] == [
        'Depth example',
        'tool',
    ]
    summaries = list(content.findall(sphinx_nodes.desc))
    assert len(summaries) == (0 if nested == 'none' else 2)


def test_maxdepth_with_commands_filter(build):
    app, content = build(
        options='   :nested: full\n   :maxdepth: 2\n   :commands: manage\n'
    )
    assert not app._warning.getvalue()
    # Filtering remains scoped to the root, not recursively propagated.
    assert [node.astext() for node in content.findall(nodes.title)] == [
        'Depth example',
        'tool',
        'manage',
        'create',
        'users',
    ]


def test_maxdepth_relative_to_subgroup(build):
    app, content = build('admin', '   :nested: full\n   :maxdepth: 1\n')
    assert not app._warning.getvalue()
    assert [node.astext() for node in content.findall(nodes.title)] == [
        'Depth example',
        'tool',
        'create',
        'users',
    ]


def test_maxdepth_with_show_nested(build):
    with pytest.warns(DeprecationWarning, match="':show-nested:' is deprecated"):
        app, content = build(options='   :show-nested:\n   :maxdepth: 1\n')
    assert not app._warning.getvalue()
    assert [node.astext() for node in content.findall(nodes.title)] == [
        'Depth example',
        'tool',
        'manage',
        'status',
    ]


@pytest.mark.parametrize('value', ['-1', 'abc', '1.5', ''])
def test_invalid_maxdepth(build, value):
    app, content = build(options=f'   :nested: full\n   :maxdepth: {value}\n')
    warning = app._warning.getvalue()
    assert 'maxdepth' in warning
    assert 'invalid option value' in warning
    assert [node.astext() for node in content.findall(nodes.title)] == ['Depth example']
