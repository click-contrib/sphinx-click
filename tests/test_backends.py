"""Exercise both command hierarchies in the same interpreter."""

import importlib
import pickle
from enum import Enum

import pytest
from docutils import nodes

from sphinx_click import ext


@pytest.fixture(params=['click', 'asyncclick'])
def backend(request):
    return pytest.importorskip(request.param)


def test_format_command(backend):
    @backend.command()
    @backend.option('--color', type=backend.Choice(['red', 'blue']), envvar='COLOR')
    @backend.argument('name', envvar='NAME')
    async def hello(color, name):
        """A greeting."""
        raise AssertionError('Documentation must not execute callbacks')

    ctx = backend.Context(hello, info_name='hello')
    lines = list(ext._format_command(ctx, nested=ext.NESTED_FULL))
    text = '\n'.join(lines)
    assert 'A greeting.' in lines
    assert '.. option:: --color <color>' in lines
    assert '    :options: red | blue' in lines
    assert '.. option:: NAME' in lines
    assert '.. envvar:: COLOR' in lines
    assert '.. envvar:: NAME' in lines
    assert ':option:`--color`' in text
    assert ':option:`NAME`' in text


def test_enum_choices(backend):
    class Color(Enum):
        RED = 1
        BLUE = 2

    @backend.command()
    @backend.option('--color', type=backend.Choice(Color))
    def paint(color):
        pass

    ctx = backend.Context(paint, info_name='paint')
    lines = list(ext._format_command(ctx, nested=ext.NESTED_FULL))
    assert '    :options: RED | BLUE' in lines


def test_lazy_commands(backend):
    @backend.command()
    def hello():
        """A greeting."""

    class LazyGroup(backend.Group):
        def list_commands(self, ctx):
            return ['alias']

        def get_command(self, ctx, name):
            assert name == 'alias'
            return hello

    group = LazyGroup('cli')
    ctx = backend.Context(group)
    assert ext._filter_commands(ctx) == [('alias', hello)]
    assert ext._filter_commands(ctx, ['missing']) == []


@pytest.mark.parametrize('nested', ['short', 'full'])
@pytest.mark.parametrize('collection', [False, True])
def test_mixed_build(make_app, rootdir, monkeypatch, nested, collection):
    pytest.importorskip('asyncclick')
    srcdir = rootdir / 'mixed-backends'
    index = srcdir / 'index.rst'
    index.write_text(
        'Mixed backends\n==============\n\n'
        + '\n'.join(
            f'.. click:: mixed_commands:{backend}_{"collection" if collection else "group"}\n'
            f'   :prog: {backend}\n'
            f'   :nested: {nested}\n'
            '   :commands: hello\n'
            for backend in ('sync', 'async')
        ),
        encoding='utf-8',
    )
    # Check that each command is given its own backend's context, including
    # nested commands and collection sources.
    for name in ('click', 'asyncclick'):
        backend = importlib.import_module(name)
        context = backend.Context

        class CheckedContext(context):
            def __init__(self, command, *args, _backend=backend, **kwargs):
                assert isinstance(command, _backend.Command)
                assert kwargs.get('parent') is None or isinstance(
                    kwargs['parent'], _backend.Context
                )
                super().__init__(command, *args, **kwargs)

        monkeypatch.setattr(backend, 'Context', CheckedContext)

    app = make_app('xml', srcdir=srcdir, warningiserror=True)
    app.build()
    assert not app._warning.getvalue()
    content = pickle.loads((app.doctreedir / 'index.doctree').read_bytes())
    text = content.astext()
    assert 'Synchronous commands.' in text
    assert 'Asynchronous commands.' in text
    if nested == 'full':
        titles = [node.astext() for node in content.findall(nodes.title)]
        assert titles.count('hello') == 2
        assert text.count('red | blue') == 2
        assert text.count('COLOR') >= 2
        assert text.count('NAME') >= 2


@pytest.mark.parametrize('fail', [False, True])
def test_lazy_discovery_activates_context_and_cleans_up(backend, fail):
    events = []

    @backend.command()
    def hello():
        raise AssertionError('Documentation must not execute callbacks')

    class LazyGroup(backend.Group):
        def list_commands(self, ctx):
            assert backend.get_current_context() is ctx
            ctx.call_on_close(lambda: events.append('closed'))
            return ['hello']

        def get_command(self, ctx, name):
            assert backend.get_current_context() is ctx
            if fail:
                raise RuntimeError('discovery failed')
            return hello

    ctx = backend.Context(LazyGroup('cli'))
    if fail:
        with pytest.raises(RuntimeError, match='discovery failed'):
            ext._get_lazyload_commands(ctx)
    else:
        assert ext._get_lazyload_commands(ctx) == {'hello': hello}
    assert backend.get_current_context(silent=True) is None
    assert events == ['closed']


def test_asyncclick_discovery_awaits_cleanup():
    backend = pytest.importorskip('asyncclick')
    events = []

    async def cleanup():
        events.append('closed')

    class LazyGroup(backend.Group):
        def list_commands(self, ctx):
            ctx.call_on_close(cleanup)
            return []

    ctx = backend.Context(LazyGroup('cli'))
    assert ext._get_lazyload_commands(ctx) == {}
    assert events == ['closed']
    assert backend.get_current_context(silent=True) is None
