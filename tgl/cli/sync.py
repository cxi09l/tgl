import click

from tgl import history


@click.command("sync", short_help="stores what changed in Toggl in the local history")
@click.pass_context
def sync(ctx):
    """
    Fetches everything that changed in Toggl since the last sync and stores it in the local history, so that
    time entries stay visible as they were before they were edited or deleted. Changes nothing in Toggl.

    The first sync covers the last three months. The history is stored in ~/.tgl/tgl.db (ENV: TGL_DB).
    """
    count = history.sync(ctx.obj["config"])

    if count:
        click.echo("Stored {} new {}.".format(count, "version" if count == 1 else "versions"))
    else:
        click.echo("Nothing changed since the last sync.")
