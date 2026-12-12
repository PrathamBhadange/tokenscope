class Tokenscope < Formula
  desc "Analyze coding-agent session logs for token consumption and cost optimization"
  homepage "https://github.com/tokenscope/tokenscope"
  url "https://github.com/tokenscope/tokenscope/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "REPLACE_WITH_SHA256_OF_SOURCE_TARBALL"
  license "MIT"
  head "https://github.com/tokenscope/tokenscope.git", branch: "main"

  depends_on "python@3.11"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "TokenScope", shell_output("#{bin}/tokenscope --help")
    assert_match "analyze", shell_output("#{bin}/tokenscope --help")
  end
end