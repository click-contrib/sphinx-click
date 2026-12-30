import pickle
import sys
from types import ModuleType

import pytest
from docutils import nodes
from sphinx import addnodes as sphinx_nodes

from sphinx_click import ext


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


def test_mock_import_compatibility():
    """Test that sphinx_click.ext.mock is callable after sphinx.ext.autodoc.mock is imported.

    Regression test for https://github.com/click-contrib/sphinx-click/issues/159

    When sphinx_autodoc_typehints imports `from sphinx.ext.autodoc.mock import mock`,
    it causes Python to bind the submodule as an attribute on sphinx.ext.autodoc,
    which can shadow the re-exported mock function. sphinx_click must import mock
    directly from the submodule to avoid this issue.
    """
    # Simulate sphinx_autodoc_typehints being loaded first
    from sphinx.ext.autodoc.mock import mock  # noqa: F401

    # Now import sphinx_click (as would happen during Sphinx extension loading)
    import sphinx_click.ext

    # Verify the mock function is callable
    with sphinx_click.ext.mock([]):
        pass


def test_basics(make_app, rootdir):
    srcdir = rootdir / 'basics'
    app = make_app('xml', srcdir=srcdir)
    app.build()

    # TODO: rather than using the pickled doctree, we should decode the XML
    content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())

    # doc has format like so:
    #
    # document:
    #   section:
    #     title:
    #     section:
    #       title:
    #       paragraph:
    #       rubric:  (Usage)
    #       literal_block:
    #       rubric:  (Commands)
    #       index:
    #       desc:
    #         desc_signature:
    #         desc_signature:
    #       index:
    #       desc:
    #         desc_signature:
    #         desc_signature:

    section = content[0][1]
    assert isinstance(section, nodes.section)

    assert isinstance(section[0], nodes.title)
    assert section[0].astext() == 'greet'
    assert isinstance(section[1], nodes.paragraph)
    assert section[1].astext() == 'A sample command group.'
    assert isinstance(section[2], nodes.rubric)
    assert section[2].astext() == 'Usage'
    assert isinstance(section[3], nodes.literal_block)

    assert isinstance(section[4], nodes.rubric)
    assert section[4].astext() == 'Commands'
    assert isinstance(section[5], sphinx_nodes.index)
    assert isinstance(section[6], sphinx_nodes.desc)
    assert section[6].astext() == 'hello\n\nGreet a user.'
    assert isinstance(section[7], sphinx_nodes.index)
    assert isinstance(section[8], sphinx_nodes.desc)
    assert section[8].astext() == 'world\n\nGreet the world.'


def test_commands(make_app, rootdir):
    srcdir = rootdir / 'commands'
    app = make_app('xml', srcdir=srcdir)
    app.build()

    # TODO: rather than using the pickled doctree, we should decode the XML
    content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())

    # doc has format like so:
    #
    # document:
    #   section:
    #     title:
    #     section:
    #       title:
    #       paragraph:
    #       rubric:  (Usage)
    #       literal_block:
    #       rubric:  (Commands)
    #       index:
    #       desc:
    #         desc_signature:
    #         desc_signature:

    section = content[0][1]
    assert isinstance(section, nodes.section)

    assert isinstance(section[0], nodes.title)
    assert section[0].astext() == 'greet'
    assert isinstance(section[1], nodes.paragraph)
    assert section[1].astext() == 'A sample command group.'
    assert isinstance(section[2], nodes.rubric)
    assert section[2].astext() == 'Usage'
    assert isinstance(section[3], nodes.literal_block)

    # we should only show a single command, 'world'
    assert isinstance(section[4], nodes.rubric)
    assert section[4].astext() == 'Commands'
    assert isinstance(section[5], sphinx_nodes.index)
    assert isinstance(section[6], sphinx_nodes.desc)
    assert section[6].astext() == 'world\n\nGreet the world.'


def test_nested_full(make_app, rootdir):
    srcdir = rootdir / 'nested-full'
    app = make_app('xml', srcdir=srcdir)
    app.build()

    # TODO: rather than using the pickled doctree, we should decode the XML
    content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())

    # doc has format like so:
    #
    # document:
    #   section:
    #     title:
    #     section:
    #       title:
    #       paragraph:
    #       rubric:  (Usage)
    #       literal_block:
    #       section:
    #         title
    #         paragraph
    #         rubric:  (Usage)
    #         literal_block
    #         ...
    #       section:
    #         title
    #         paragraph
    #         rubric:  (Usage)
    #         literal_block

    section = content[0][1]
    assert isinstance(section, nodes.section)

    assert isinstance(section[0], nodes.title)
    assert section[0].astext() == 'greet'
    assert isinstance(section[1], nodes.paragraph)
    assert section[1].astext() == 'A sample command group.'
    assert isinstance(section[2], nodes.rubric)
    assert section[2].astext() == 'Usage'
    assert isinstance(section[3], nodes.literal_block)

    subsection_a = section[4]
    assert isinstance(subsection_a, nodes.section)

    assert isinstance(subsection_a[0], nodes.title)
    assert subsection_a[0].astext() == 'bonjour'
    assert subsection_a['ids'] == ['greet-bonjour']
    assert isinstance(subsection_a[1], nodes.paragraph)
    assert subsection_a[1].astext() == 'Greet a user.'
    assert isinstance(subsection_a[2], nodes.rubric)
    assert subsection_a[2].astext() == 'Usage'
    assert isinstance(subsection_a[3], nodes.literal_block)
    assert subsection_a[3].astext().startswith('greet bonjour ')
    # we don't need to verify the rest of this: that's done elsewhere

    subsection_b = section[5]
    assert isinstance(subsection_b, nodes.section)

    assert isinstance(subsection_b[0], nodes.title)
    assert subsection_b[0].astext() == 'world'
    assert isinstance(subsection_b[1], nodes.paragraph)
    assert subsection_b[1].astext() == 'Greet the world.'
    assert isinstance(subsection_b[2], nodes.rubric)
    assert subsection_b[2].astext() == 'Usage'
    assert isinstance(subsection_b[3], nodes.literal_block)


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


@pytest.mark.parametrize('command', ['cli', 'collection', 'nested_collection'])
@pytest.mark.parametrize('nested', [None, 'short', 'full', 'none'])
def test_hide_header(build, command_module, command, nested):
    """Hide root documentation without changing the nested command rendering."""
    root = getattr(command_module, command)
    root.help = 'Omitted root description.'
    root.epilog = 'Omitted root epilog.'
    backend = ext._get_click_module(root)
    root.params.append(
        backend.Option(['--root-option'], envvar='ROOT_ENV', help='Root option.')
    )
    options = '   :hide-header:\n'
    if nested is not None:
        options += f'   :nested: {nested}\n'
    app, content = build(command, options)
    assert not app._warning.getvalue()
    text = content.astext()
    assert 'Omitted root description.' not in text
    assert 'Omitted root epilog.' not in text
    assert 'root-option' not in text
    assert 'ROOT_ENV' not in text
    section = content[0]
    assert isinstance(section, nodes.section)
    assert isinstance(section[0], nodes.title)
    assert section[0].astext() == 'Depth example'

    titles = [node.astext() for node in section.findall(nodes.title)]
    assert 'tool' not in titles
    assert 'Hidden documentation.' not in text
    if nested == 'full':
        expected = ['Depth example']
        if command == 'nested_collection':
            expected.append('bundle')
        if command != 'cli':
            expected.append('source')
        expected.extend(['manage', 'create', 'users', 'list', 'status'])
        assert titles == expected
        assert isinstance(section[1], nodes.section)
        assert isinstance(section[1][0], nodes.title)
        assert section[1][0].astext() == expected[1]
        assert '--name' in text
        if command == 'cli':
            assert 'tool manage create [OPTIONS]' in text
    elif nested == 'none':
        assert text == 'Depth example'
    else:
        assert titles == ['Depth example']
        commands = section[1]
        assert isinstance(commands, nodes.container)
        assert isinstance(commands[0], nodes.rubric)
        assert commands[0].astext() == 'Commands'
        assert isinstance(commands[1], sphinx_nodes.index)
        assert isinstance(commands[2], sphinx_nodes.desc)
        assert commands[2].astext() == 'manage\n\nAdministration documentation.'
        assert isinstance(commands[3], sphinx_nodes.index)
        assert isinstance(commands[4], sphinx_nodes.desc)
        assert commands[4].astext() == 'status\n\nStatus documentation.'
        assert not list(content.findall(nodes.literal_block))
    # Short summaries are block elements, not children of a paragraph.
    for paragraph in content.findall(nodes.paragraph):
        assert not any(
            isinstance(child, (sphinx_nodes.desc, nodes.rubric, nodes.literal_block))
            for child in paragraph.children
        )


@pytest.mark.parametrize('depth', [1, 2])
def test_hide_header_maxdepth(build, depth):
    app, content = build(
        options=f'   :hide-header:\n   :nested: full\n   :maxdepth: {depth}\n'
    )
    assert not app._warning.getvalue()
    expected = ['Depth example', 'manage']
    if depth == 2:
        expected.extend(['create', 'users'])
    expected.append('status')
    assert [node.astext() for node in content.findall(nodes.title)] == expected


@pytest.mark.parametrize('nested', ['short', 'full'])
def test_hide_header_filter(build, nested):
    app, content = build(
        options=f'   :hide-header:\n   :nested: {nested}\n   :commands: manage\n'
    )
    assert not app._warning.getvalue()
    assert 'Administration documentation.' in content.astext()
    assert 'Status documentation.' not in content.astext()
    if nested == 'full':
        assert 'Create documentation.' in content.astext()


@pytest.mark.parametrize('nested', [None, 'short', 'full', 'none'])
def test_hide_header_leaf(build, command_module, nested):
    command_module.leaf = command_module.admin.commands['create']
    options = '   :hide-header:\n'
    if nested is not None:
        options += f'   :nested: {nested}\n'
    app, content = build('leaf', options)
    assert not app._warning.getvalue()
    assert content.astext() == 'Depth example'


def test_hide_header_only_hidden_children(build, command_module):
    for child in command_module.cli.commands.values():
        child.hidden = True
    app, content = build(options='   :hide-header:\n')
    assert not app._warning.getvalue()
    assert content.astext() == 'Depth example'


def test_hide_header_hidden_root(build, command_module):
    command_module.cli.hidden = True
    app, content = build(options='   :hide-header:\n   :nested: full\n')
    assert not app._warning.getvalue()
    assert content.astext() == 'Depth example'


def _command_summaries(content):
    return [
        node.astext().split('\n')[0]
        for node in content.findall(sphinx_nodes.desc)
        if node.get('objtype') == 'object'
    ]


@pytest.mark.parametrize('command', ['cli', 'collection', 'nested_collection'])
@pytest.mark.parametrize('depth', [0, 1, 2, 3])
def test_nested_complete(build, command, depth):
    app, content = build(command, f'   :nested: complete\n   :maxdepth: {depth}\n')
    assert not app._warning.getvalue()
    expected = ['manage', 'status']
    if depth != 1:
        expected.extend(['create', 'users'])
        if depth != 2:
            expected.append('list')
    assert _command_summaries(content) == expected
    titles = [node.astext() for node in content.findall(nodes.title)]
    assert 'manage' in titles and 'status' in titles
    assert ('create' in titles) == (depth != 1)
    assert ('list' in titles) == (depth not in (1, 2))
    # Each ordinary command gets one usage block, not a second copy from
    # generating the overview. Collection source headings have no usage.
    usages = list(content.findall(nodes.literal_block))
    assert len(usages) == 3 + (2 if depth != 1 else 0) + (
        1 if depth not in (1, 2) else 0
    )
    assert content.astext().count('Root documentation.') == 1
    assert 'Hidden documentation.' not in content.astext()
    if depth != 1:
        assert '--name' in content.astext()


def test_nested_complete_filter(build):
    app, content = build(options='   :nested: complete\n   :commands: manage\n')
    assert not app._warning.getvalue()
    assert _command_summaries(content) == ['manage', 'create', 'users', 'list']
    assert 'Status documentation.' not in content.astext()


def test_nested_complete_default_depth(build):
    app, content = build(options='   :nested: complete\n')
    assert not app._warning.getvalue()
    assert _command_summaries(content) == [
        'manage',
        'status',
        'create',
        'users',
        'list',
    ]


def test_nested_complete_subgroup(build):
    app, content = build('admin', '   :nested: complete\n   :maxdepth: 1\n')
    assert not app._warning.getvalue()
    assert _command_summaries(content) == ['create', 'users']
    assert 'List documentation.' not in content.astext()


def test_nested_complete_leaf(build, command_module):
    command_module.leaf = command_module.admin.commands['create']
    app, content = build('leaf', '   :nested: complete\n')
    assert not app._warning.getvalue()
    assert _command_summaries(content) == []
    assert len(list(content.findall(nodes.literal_block))) == 1
    assert 'Create documentation.' in content.astext()


def test_nested_auto_envvar_prefix(make_app, rootdir, monkeypatch):
    """Propagate ``auto_envvar_prefix`` from ``context_settings`` in Sphinx builds."""
    import click

    module = ModuleType('envvar_commands')

    @click.group(context_settings={'auto_envvar_prefix': 'my-app'})
    @click.option('--global-opt', help='Global option.')
    @click.option('--explicit-global', envvar='GLOBAL_ENV', help='Explicit envvar.')
    @click.option('--no-auto', allow_from_autoenv=False, help='Opt out.')
    def cli(global_opt, explicit_global, no_auto):
        """Root group."""

    @cli.group('sub-grp')
    @click.option('--grp-opt', help='Subgroup option.')
    def sub_grp(grp_opt):
        """Subgroup."""

    @sub_grp.command('run-job')
    @click.option('--job-opt', help='Job option.')
    @click.option('--explicit-job', envvar='JOB_ENV', help='Explicit job envvar.')
    @click.option('--no-auto-job', allow_from_autoenv=False, help='Job opt out.')
    @click.argument('target')
    def run_job(job_opt, explicit_job, no_auto_job, target):
        """Run a job."""

    @cli.group('override-grp', context_settings={'auto_envvar_prefix': 'alt-pfx'})
    @click.option('--alt-opt', help='Override option.')
    def override_grp(alt_opt):
        """Override group."""

    @override_grp.command('leaf')
    @click.option('--leaf-opt', help='Leaf option.')
    def leaf(leaf_opt):
        """Leaf command."""

    @click.command()
    @click.option('--shared-opt', help='Shared option.')
    def shared(shared_opt):
        """Shared command."""

    cli.add_command(shared, name='alias-a')
    cli.add_command(shared, name='alias-b')

    @click.group(context_settings={'auto_envvar_prefix': 'src-pfx'})
    def src():
        """Source group."""

    @src.command('hello')
    @click.option('--who', help='Who to greet.')
    def hello(who):
        """Say hello."""

    coll = click.CommandCollection(
        name='coll', sources=[src], context_settings={'auto_envvar_prefix': 'coll-pfx'}
    )
    plain_coll = click.CommandCollection(name='plain-coll', sources=[src])

    module.cli = cli
    module.coll = coll
    module.plain_coll = plain_coll
    monkeypatch.setitem(sys.modules, module.__name__, module)

    srcdir = rootdir / 'maxdepth'
    (srcdir / 'index.rst').write_text(
        'Envvar example\n==============\n\n'
        '.. click:: envvar_commands:cli\n'
        '   :prog: tool\n'
        '   :nested: full\n\n'
        '.. click:: envvar_commands:coll\n'
        '   :prog: coll\n'
        '   :nested: full\n\n'
        '.. click:: envvar_commands:plain_coll\n'
        '   :prog: plain-coll\n'
        '   :nested: full\n',
        encoding='utf-8',
    )

    app = make_app('xml', srcdir=srcdir, warningiserror=True)
    for _ in range(2):
        app.build(force_all=True)
        assert not app._warning.getvalue()
        content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())
        text = content.astext()

        for expected in (
            'MY_APP_GLOBAL_OPT',
            'GLOBAL_ENV',
            'MY_APP_SUB_GRP_GRP_OPT',
            'MY_APP_SUB_GRP_RUN_JOB_JOB_OPT',
            'JOB_ENV',
            'ALT_PFX_ALT_OPT',
            'ALT_PFX_LEAF_LEAF_OPT',
            'MY_APP_ALIAS_A_SHARED_OPT',
            'MY_APP_ALIAS_B_SHARED_OPT',
            'COLL_PFX_HELLO_WHO',
        ):
            assert expected in text

        for unexpected in (
            'MY_APP_NO_AUTO',
            'MY_APP_EXPLICIT_GLOBAL',
            'MY_APP_SUB_GRP_RUN_JOB_NO_AUTO_JOB',
            'MY_APP_SUB_GRP_RUN_JOB_TARGET',
            'MY_APP_OVERRIDE_GRP_ALT_OPT',
            'SRC_PFX_HELLO_WHO',
        ):
            assert unexpected not in text

        # Caller Parameter objects remain unmutated after repeated builds.
        assert cli.params[0].envvar is None
        assert sub_grp.params[0].envvar is None
        assert run_job.params[0].envvar is None
        assert shared.params[0].envvar is None
        assert hello.params[0].envvar is None


def test_nested_auto_envvar_prefix_hide_header(make_app, rootdir, monkeypatch):
    """``:hide-header:`` still propagates the root group's ``auto_envvar_prefix``."""
    import click

    module = ModuleType('envvar_hide_header_commands')

    @click.group(context_settings={'auto_envvar_prefix': 'my-app'})
    @click.option('--global-opt', help='Global option.')
    def cli(global_opt):
        """Root group."""

    @cli.group('sub-grp')
    @click.option('--grp-opt', help='Subgroup option.')
    def sub_grp(grp_opt):
        """Subgroup."""

    @sub_grp.command('run-job')
    @click.option('--job-opt', help='Job option.')
    def run_job(job_opt):
        """Run a job."""

    module.cli = cli
    monkeypatch.setitem(sys.modules, module.__name__, module)

    srcdir = rootdir / 'maxdepth'
    (srcdir / 'index.rst').write_text(
        'Hidden header envvars\n=====================\n\n'
        '.. click:: envvar_hide_header_commands:cli\n'
        '   :prog: tool\n'
        '   :nested: full\n'
        '   :hide-header:\n',
        encoding='utf-8',
    )
    app = make_app('xml', srcdir=srcdir, warningiserror=True)
    app.build()
    assert not app._warning.getvalue()
    text = pickle.loads((app.doctreedir / 'index.doctree').read_bytes()).astext()
    assert 'MY_APP_GLOBAL_OPT' not in text
    assert 'MY_APP_SUB_GRP_GRP_OPT' in text
    assert 'MY_APP_SUB_GRP_RUN_JOB_JOB_OPT' in text
