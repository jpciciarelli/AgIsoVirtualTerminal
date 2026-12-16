if(NOT TARGET JUCE::JUCE)
  include(FetchContent)
  FetchContent_Declare(
    JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG wayland
    GIT_SHALLOW TRUE)
  FetchContent_MakeAvailable(JUCE)
endif()
