"""Regression tests for command discovery that needs an active context."""

import pickle
import sys
from types import ModuleType

import click
import pytest
from docutils import nodes

from sphinx_click import ext


def test_lazy_context_is_active_and_closed():
    events = []

    @click.command()
    def hello():
        raise AssertionError("documentation must not execute commands")

    class LazyGroup(click.Group):
        def list_commands(self, ctx):
            assert click.get_current_context() is ctx
            ctx.call_on_close(lambda: events.append("closed"))
            return ["hello"]

        def get_command(self, ctx, name):
            assert click.get_current_context() is ctx
            return hello

    ctx = click.Context(LazyGroup())
    assert ext._get_lazyload_commands(ctx) == {"hello": hello}
    assert click.get_current_context(silent=True) is None
    assert events == ["closed"]


@pytest.mark.parametrize("mode", ["full", "complete"])
def test_flask_lazy_commands(make_app, rootdir, monkeypatch, mode):
    flask = pytest.importorskip("flask")
    from flask.cli import FlaskGroup, with_appcontext

    module = ModuleType("flask_commands")
    created = []
    teardowns = []

    def create_app():
        app = flask.Flask(__name__)
        app.config["DYNAMIC_COMMANDS"] = ["foo", "bar"]

        @app.teardown_appcontext
        def teardown(error):
            teardowns.append(error)

        created.append(app)
        return app

    class DynamicGroup(click.Group):
        @with_appcontext
        def list_commands(self, ctx):
            return flask.current_app.config["DYNAMIC_COMMANDS"]

        @with_appcontext
        def get_command(self, ctx, name):
            @click.command(name=name, help=f"Help for {name}")
            def command():
                raise AssertionError("documentation must not execute commands")

            assert flask.current_app.config["DYNAMIC_COMMANDS"]
            return command

    @click.group(cls=FlaskGroup, create_app=create_app)
    def cli():
        raise AssertionError("documentation must not execute commands")

    @cli.group(cls=DynamicGroup)
    def dynamic():
        raise AssertionError("documentation must not execute commands")

    module.cli = cli
    monkeypatch.setitem(sys.modules, module.__name__, module)
    srcdir = rootdir / "maxdepth"
    (srcdir / "index.rst").write_text(
        "Flask CLI\n=========\n\n"
        ".. click:: flask_commands:cli\n"
        "   :prog: tool\n"
        f"   :nested: {mode}\n",
        encoding="utf-8",
    )
    app = make_app("xml", srcdir=srcdir, warningiserror=True)
    app.build()
    content = pickle.loads((app.doctreedir / "index.doctree").read_bytes())
    titles = [node.astext() for node in content.findall(nodes.title)]
    assert "foo" in titles
    assert "bar" in titles
    assert "Help for foo" in content.astext()
    assert len(created) == 1
    assert teardowns
    assert not flask.has_app_context()
    assert click.get_current_context(silent=True) is None


def test_lazy_context_cleanup_restores_outer_context_on_error():
    events = []

    class FailingGroup(click.Group):
        def list_commands(self, ctx):
            ctx.call_on_close(lambda: events.append("closed"))
            assert click.get_current_context() is ctx
            raise RuntimeError("discovery failed")

    outer = click.Context(click.Command("outer"))
    child = click.Context(FailingGroup(), parent=outer)
    with outer:
        with pytest.raises(RuntimeError, match="discovery failed"):
            ext._get_lazyload_commands(child)
        assert click.get_current_context() is outer
        assert events == ["closed"]
    assert click.get_current_context(silent=True) is None


def test_flask_explicit_script_info_is_preserved():
    flask = pytest.importorskip("flask")
    from flask.cli import FlaskGroup, ScriptInfo

    def create_app():
        return flask.Flask(__name__)

    info = ScriptInfo(create_app=create_app)
    command = FlaskGroup(context_settings={"obj": info})
    ctx = ext._create_context(command, "cli", None)
    assert ctx.obj is info
