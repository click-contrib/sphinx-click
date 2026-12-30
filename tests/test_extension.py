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
    def build(command='cli', options='', *, extra_rst='', **confoverrides):
        srcdir = rootdir / 'maxdepth'
        (srcdir / 'index.rst').write_text(
            'Depth example\n=============\n\n'
            f'.. click:: maxdepth_commands:{command}\n'
            '   :prog: tool\n' + options + extra_rst,
            encoding='utf-8',
        )
        app = make_app('xml', srcdir=srcdir, confoverrides=confoverrides)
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


def test_myst_click(make_app, rootdir, command_module):
    # A literal fence in the command help must not end the generated content.
    command_module.admin.help = 'Example::\n\n  ```\n\nMore text.'
    srcdir = rootdir / 'maxdepth'
    (srcdir / 'index.md').write_text(
        '# Commands\n\n'
        '```{click} maxdepth_commands:admin\n'
        ':prog: tool\n'
        ':nested: full\n'
        ':commands: create\n'
        '```\n\n'
        'See {option}`tool create --name`.\n',
        encoding='utf-8',
    )
    app = make_app(
        'xml',
        srcdir=srcdir,
        confoverrides={'extensions': ['sphinx_click', 'myst_parser']},
    )
    app.build()
    assert not app._warning.getvalue()
    content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())
    assert [node.astext() for node in content.findall(nodes.rubric)] == [
        'Usage',
        'Usage',
        'Options',
    ]
    assert '```' in [node.astext() for node in content.findall(nodes.literal_block)]
    assert '--name <name>' in content.astext()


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


@pytest.mark.parametrize('show', [None, True, False])
def test_show_argument_labels(build, command_module, show):
    """Leave out the argument labels, but keep the arguments and their help."""
    backend = ext._get_click_module(command_module.cli)
    source = backend.Argument(['source'])
    source.help = 'File to read.'
    command_module.copy = backend.Command(
        'copy',
        params=[
            source,
            backend.Argument(['target']),
            backend.Argument(['extra'], required=False, nargs=-1),
        ],
    )
    confoverrides = {}
    if show is not None:
        confoverrides['sphinx_click_show_argument_labels'] = show
    app, content = build('copy', **confoverrides)
    assert not app._warning.getvalue()

    descriptions = {
        node[0].astext(): node[1].astext()
        for node in content.findall(sphinx_nodes.desc)
    }
    if show is False:
        assert descriptions == {'SOURCE': 'File to read.', 'TARGET': '', 'EXTRA': ''}
    else:
        assert descriptions == {
            'SOURCE': 'Required argument\n\nFile to read.',
            'TARGET': 'Required argument',
            'EXTRA': 'Optional argument(s)',
        }


@pytest.mark.parametrize(
    'show, options, argument_sections',
    [
        (None, '', 1),
        (False, '   :nested: full\n', 0),
        (True, '   :hide-arguments:\n', 0),
        (None, '   :hide-arguments:\n   :nested: full\n', 0),
    ],
)
def test_show_arguments(build, command_module, show, options, argument_sections):
    backend = ext._get_click_module(command_module.cli)
    command_module.cli.params.append(backend.Argument(['source']))
    command_module.admin.params.append(backend.Argument(['target']))
    confoverrides = {}
    if show is not None:
        confoverrides['sphinx_click_show_arguments'] = show
    app, content = build(options=options, **confoverrides)
    assert not app._warning.getvalue()
    rubrics = [node.astext() for node in content.findall(nodes.rubric)]
    assert rubrics.count('Arguments') == argument_sections
    usages = [node.astext() for node in content.findall(nodes.literal_block)]
    assert 'SOURCE' in usages[0]
    if ':nested: full' in options:
        assert 'TARGET' in usages[1]


def test_hide_arguments_is_directive_local(build, command_module):
    backend = ext._get_click_module(command_module.cli)
    command_module.cli.params.append(backend.Argument(['source']))
    app, content = build(
        options='   :hide-arguments:\n',
        extra_rst='\n.. click:: maxdepth_commands:cli\n   :prog: other\n',
    )
    assert not app._warning.getvalue()
    hidden, shown = content[0][1:]
    assert 'Arguments' not in hidden.astext()
    assert 'Arguments' in shown.astext()


@pytest.mark.parametrize('hide', [False, True])
def test_argument_envvar_reference(build, command_module, hide):
    backend = ext._get_click_module(command_module.cli)
    command_module.copy = backend.Command(
        'copy',
        params=[
            backend.Argument(['source'], envvar='COPY_SOURCE'),
            backend.Option(['--force'], envvar='COPY_FORCE', is_flag=True),
        ],
    )
    confoverrides = {'sphinx_click_show_arguments': False} if hide else {}
    app, content = build('copy', nitpicky=True, **confoverrides)
    assert not app._warning.getvalue()
    assert 'Environment variables' in content.astext()
    assert 'Provide a default for SOURCE' in content.astext()
    references = [
        node['reftarget'] for node in content.findall(sphinx_nodes.pending_xref)
    ]
    assert references == (['--force'] if hide else ['SOURCE', '--force'])
    if hide:
        assert any(node.astext() == 'SOURCE' for node in content.findall(nodes.literal))


@pytest.mark.parametrize(
    'name', ['description', 'usage', 'options', 'arguments', 'envvars', 'epilog']
)
def test_process_events(make_app, rootdir, command_module, name):
    """Emit each documented event and use the lines its handler adds."""
    backend = ext._get_click_module(command_module.cli)
    command_module.copy = backend.Command(
        'copy',
        help='Copy documentation.',
        epilog='Copy epilog.',
        params=[
            backend.Argument(['source']),
            backend.Option(['--mode'], envvar='COPY_MODE'),
        ],
    )
    srcdir = rootdir / 'maxdepth'
    (srcdir / 'index.rst').write_text(
        'Event example\n=============\n\n'
        '.. click:: maxdepth_commands:copy\n'
        '   :prog: copy\n',
        encoding='utf-8',
    )

    def process_lines(app, ctx, lines):
        assert ctx.command is command_module.copy
        lines.extend(['', f'Added to {name}.', ''])

    app = make_app('xml', srcdir=srcdir)
    app.connect(f'sphinx-click-process-{name}', process_lines)
    app.build()
    assert not app._warning.getvalue()
    content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())
    assert content.astext().count(f'Added to {name}.') == 1
