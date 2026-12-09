# Copyright Modal Labs 2024
import pytest
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from modal._utils.docker_utils import extract_copy_command_patterns, find_dockerignore_file

from .supports.skip import skip_windows


@pytest.mark.parametrize(
    ("copy_commands", "expected_patterns"),
    [
        (
            ["CoPY files/dir1 ./smth_copy"],
            {"files/dir1"},
        ),
        (
            ["COPY files/*.txt /dest/", "COPY files/**/*.py /dest/"],
            {"files/*.txt", "files/**/*.py"},
        ),
        (
            ["COPY files/special/file[[]1].txt /dest/"],
            {"files/special/file[[]1].txt"},
        ),
        (
            ["COPY files/*.txt files/**/*.py /dest/"],
            {"files/*.txt", "files/**/*.py"},
        ),
        (
            [
                "copy --from=a b",
                "copy ./smth \\",
                "./foo.py \\",
                "# this is a comment",
                "./bar.py \\",
                "/x",
            ],
            {"./smth", "./foo.py", "./bar.py"},
        ),
        (
            [
                "COPY --from=a b",
            ],
            set(),
        ),
        (
            ["COPY --chmod=755 files/script.sh /dest/"],
            {"files/script.sh"},
        ),
        (
            ["COPY --chown=1000:1000 files/data.txt /dest/"],
            {"files/data.txt"},
        ),
        (
            ["COPY --chmod=644 --chown=1000:1000 files/config.json /dest/"],
            {"files/config.json"},
        ),
        (
            ["COPY --link files/app.py /dest/"],
            {"files/app.py"},
        ),
    ],
)
def test_extract_copy_command_patterns(copy_commands, expected_patterns):
    copy_command_sources = set(extract_copy_command_patterns(copy_commands))
    assert copy_command_sources == expected_patterns


@pytest.mark.usefixtures("tmp_cwd")
def test_image_dockerfile_copy_messy():
    with TemporaryDirectory(dir="./") as tmp_dir:
        dockerfile = NamedTemporaryFile("w", delete=False)
        dockerfile.write(
            f"""
FROM python:3.12-slim

WORKDIR /my-app

RUN ls

# COPY simple directory
    CoPY {tmp_dir}/dir1 ./smth_copy

RUN ls -la

# COPY multiple sources
        COPY {tmp_dir}/test.py {tmp_dir}/file10.txt /

RUN ls \\
    -l

# COPY multiple lines
copy {tmp_dir}/dir2 \\
    {tmp_dir}/file1.txt \\
# this is a comment
    {tmp_dir}/file2.txt \\
    /x

        RUN ls
        """
        )
        dockerfile.close()

        with open(dockerfile.name) as f:
            lines = f.readlines()

        assert sorted(extract_copy_command_patterns(lines)) == sorted(
            [
                f"{tmp_dir}/dir1",
                f"{tmp_dir}/test.py",
                f"{tmp_dir}/file10.txt",
                f"{tmp_dir}/dir2",
                f"{tmp_dir}/file1.txt",
                f"{tmp_dir}/file2.txt",
            ]
        )


@pytest.mark.usefixtures("tmp_cwd")
def test_find_generic_cwd_dockerignore_file():
    test_cwd = Path.cwd()
    with TemporaryDirectory(dir=test_cwd) as tmp_dir:
        tmp_path = Path(tmp_dir)
        dir1 = tmp_path / "dir1"
        dir1.mkdir()

        dockerfile_path = dir1 / "Dockerfile"
        dockerignore_path = tmp_path / ".dockerignore"
        dockerignore_path.write_text("**/*")
        assert find_dockerignore_file(test_cwd / tmp_dir, dockerfile_path) == dockerignore_path


@pytest.mark.usefixtures("tmp_cwd")
def test_dont_find_specific_dockerignore_file():
    test_cwd = Path.cwd()
    with TemporaryDirectory(dir=test_cwd) as tmp_dir:
        tmp_path = Path(tmp_dir)
        dir1 = tmp_path / "dir1"
        dir1.mkdir()

        dockerfile_path = dir1 / "foo"
        dockerignore_path = tmp_path / "foo.dockerignore"
        dockerignore_path.write_text("**/*")
        assert find_dockerignore_file(test_cwd / tmp_dir, dockerfile_path) is None


@pytest.mark.usefixtures("tmp_cwd")
def test_prefer_specific_cwd_dockerignore_file():
    test_cwd = Path.cwd()
    with TemporaryDirectory(dir=test_cwd) as tmp_dir:
        tmp_path = Path(tmp_dir)
        dir1 = tmp_path / "dir1"
        dir1.mkdir()

        dockerfile_path = tmp_path / "Dockerfile"
        generic_dockerignore_path = tmp_path / ".dockerignore"
        generic_dockerignore_path.write_text("**/*.py")
        specific_dockerignore_path = tmp_path / "Dockerfile.dockerignore"
        specific_dockerignore_path.write_text("**/*")
        assert find_dockerignore_file(test_cwd / tmp_dir, dockerfile_path) == specific_dockerignore_path
        assert find_dockerignore_file(test_cwd / tmp_dir, dockerfile_path) != generic_dockerignore_path


@pytest.mark.usefixtures("tmp_cwd")
def test_dont_find_nested_dockerignore_file():
    test_cwd = Path.cwd()
    with TemporaryDirectory(dir=test_cwd) as tmp_dir:
        tmp_path = Path(tmp_dir)
        dir1 = tmp_path / "dir1"
        dir1.mkdir()
        dir2 = dir1 / "dir2"
        dir2.mkdir()

        dockerfile_path = dir1 / "Dockerfile"
        dockerfile_path.write_text("COPY . /dummy")

        # should ignore parent ones
        generic_dockerignore_path = tmp_path / ".dockerignore"
        generic_dockerignore_path.write_text("**/*")
        specific_dockerignore_path = tmp_path / "Dockerfile.dockerignore"
        specific_dockerignore_path.write_text("**/*")

        # should ignore nested ones
        nested_generic_dockerignore_path = dir2 / ".dockerignore"
        nested_generic_dockerignore_path.write_text("**/*")
        nested_specific_dockerignore_path = dir2 / "Dockerfile.dockerignore"
        nested_specific_dockerignore_path.write_text("**/*")

        assert find_dockerignore_file(dir1, dockerfile_path) is None


@pytest.mark.usefixtures("tmp_cwd")
def test_find_next_to_dockerfile_dockerignore_file():
    test_cwd = Path.cwd()
    with TemporaryDirectory(dir=test_cwd) as tmp_dir:
        tmp_path = Path(tmp_dir)
        dir1 = tmp_path / "dir1"
        dir1.mkdir()

        dockerfile_path = dir1 / "Dockerfile"
        dockerignore_path = tmp_path / ".dockerignore"
        dockerignore_path.write_text("**/*")

        assert find_dockerignore_file(test_cwd / tmp_dir, dockerfile_path) == dockerignore_path


@pytest.mark.parametrize(
    ("dockerignore_name", "dockerfile_arg"),
    [
        ("Dockerfile.dockerignore", "proj/Dockerfile"),
        ("Dockerfile.dockerignore", "./proj/Dockerfile"),
        (".dockerignore", "proj/Dockerfile"),
        ("Dockerfile.dockerignore", "proj/../proj/Dockerfile"),
    ],
)
@pytest.mark.usefixtures("tmp_cwd")
def test_find_dockerignore_file_relative_dockerfile_path(dockerignore_name, dockerfile_arg):
    # Image.from_dockerfile passes the Dockerfile path as given (usually relative to the cwd),
    # while the context directory has already been made absolute.
    proj = Path("proj")
    proj.mkdir()
    (proj / "Dockerfile").write_text("COPY . /app")
    (proj / dockerignore_name).write_text("*.secret")

    found = find_dockerignore_file(Path.cwd(), Path(dockerfile_arg))

    assert found is not None
    assert found.resolve() == (proj / dockerignore_name).resolve()


@pytest.mark.usefixtures("tmp_cwd")
def test_find_dockerignore_file_relative_dockerfile_path_outside_context():
    # A relative Dockerfile path still must not pick up an ignore file outside the context directory.
    context = Path("context")
    context.mkdir()
    (Path("Dockerfile.dockerignore")).write_text("*.secret")

    assert find_dockerignore_file(context.absolute(), Path("Dockerfile")) is None


@skip_windows("Creating symlinks requires additional privileges on Windows")
@pytest.mark.usefixtures("tmp_cwd")
def test_find_dockerignore_file_context_directory_through_symlink():
    # The context directory may be given through a symlink (e.g. /tmp -> /private/tmp on macOS)
    # while a relative Dockerfile path is anchored at the real cwd.
    real = Path("real")
    real.mkdir()
    (real / "Dockerfile").write_text("COPY . /app")
    (real / "Dockerfile.dockerignore").write_text("*.secret")
    link = Path("link")
    link.symlink_to(real.absolute(), target_is_directory=True)

    found = find_dockerignore_file(link.absolute(), Path("real/Dockerfile"))

    assert found is not None
    assert found.resolve() == (real / "Dockerfile.dockerignore").resolve()


@skip_windows("Creating symlinks requires additional privileges on Windows")
@pytest.mark.usefixtures("tmp_cwd")
def test_find_dockerignore_file_symlinked_dockerfile_preserves_link_location_and_name():
    ctx = Path("ctx")
    ctx.mkdir()
    shared = Path("shared")
    shared.mkdir()
    (shared / "Dockerfile").write_text("COPY . /app")
    (ctx / "Dockerfile").symlink_to((shared / "Dockerfile").resolve())
    expected_external_target = ctx / "Dockerfile.dockerignore"
    expected_external_target.write_text("*.secret")

    found_external = find_dockerignore_file(ctx.absolute(), Path("ctx/Dockerfile"))
    assert found_external is not None
    assert found_external.resolve() == expected_external_target.resolve()

    templates = ctx / "templates"
    templates.mkdir()
    (templates / "base.Dockerfile").write_text("COPY . /app")
    (templates / "base.Dockerfile.dockerignore").write_text("*.base")
    (ctx / "prod.Dockerfile").symlink_to(templates / "base.Dockerfile")
    expected_renamed = ctx / "prod.Dockerfile.dockerignore"
    expected_renamed.write_text("*.prod")

    found_renamed = find_dockerignore_file(ctx.absolute(), Path("ctx/prod.Dockerfile"))
    assert found_renamed is not None
    assert found_renamed.resolve() == expected_renamed.resolve()


@skip_windows("Creating symlinks requires additional privileges on Windows")
@pytest.mark.usefixtures("tmp_cwd")
def test_find_dockerignore_file_rejects_parent_traversal_and_external_symlink_dir():
    ctx = Path("ctx")
    ctx.mkdir()
    outside = Path("outside")
    outside.mkdir()
    (outside / "Dockerfile").write_text("COPY . /app")
    (outside / "Dockerfile.dockerignore").write_text("*.outside")

    assert find_dockerignore_file(ctx.absolute(), Path("ctx/../outside/Dockerfile")) is None

    (ctx / "linkdir").symlink_to(outside.resolve(), target_is_directory=True)
    assert find_dockerignore_file(ctx.absolute(), Path("ctx/linkdir/Dockerfile")) is None

    fallback = ctx / ".dockerignore"
    fallback.write_text("*.ctx")
    assert find_dockerignore_file(ctx.absolute(), Path("ctx/../outside/Dockerfile")) == fallback.absolute()
    assert find_dockerignore_file(ctx.absolute(), Path("ctx/linkdir/Dockerfile")) == fallback.absolute()
