class Bloodsim < Formula
  desc "Zero-JVM, deterministic, cross-platform Android APK simulator written in Pure Blood"
  homepage "https://github.com/rfaturriza/bloodsim"
  version "1.0.0"
  license "Apache-2.0"

  on_macos do
    on_arm do
      url "https://github.com/rfaturriza/bloodsim/releases/download/v#{version}/bloodsim-v#{version}-macos-arm64.tar.gz"
      sha256 "REPLACE_WITH_MACOS_ARM64_SHA256"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/rfaturriza/bloodsim/releases/download/v#{version}/bloodsim-v#{version}-linux-x86_64.tar.gz"
      sha256 "REPLACE_WITH_LINUX_X86_64_SHA256"
    end
  end

  def install
    bin.install "bloodsim"
    doc.install "README.md", "CHANGELOG.md", "LICENSE", "NOTICE"
  end

  test do
    assert_match "bloodsim", shell_output("#{bin}/bloodsim --version")
    assert_match "digest=", shell_output("#{bin}/bloodsim bench-snapshot")
  end
end
