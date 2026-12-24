package noca

/** What saves steps in often used apps. Told to the AI, which would otherwise tap its way through menus. */
object Ways {
    /** Addresses that open the app right at the result. All of them are documented by the makers of the apps, or have worked for years. */
    const val LINKS = """- Fastest of all are links that open an app right at the result. Use open_link with these (spaces as +) instead of opening the app and searching:
  YouTube: https://www.youtube.com/results?search_query=WORDS
  way to a place: https://www.google.com/maps/dir/?api=1&destination=PLACE ; places near here: https://www.google.com/maps/search/?api=1&query=WORDS
  find an app to install: https://play.google.com/store/search?q=WORDS&c=apps
  WhatsApp, only if you know the number: https://wa.me/NUMBER?text=WORDS (country code first, no plus)
  Spotify: https://open.spotify.com/search/WORDS ; Amazon: https://www.amazon.in/s?k=WORDS ; Flipkart: https://www.flipkart.com/search?q=WORDS ; web: https://www.google.com/search?q=WORDS"""

    private val hints = mapOf(
        "com.whatsapp" to "To write to somebody: press the search at the top, type the name, press the chat with exactly that name, type into the field Message, press Send.",
        "com.whatsapp.w4b" to "To write to somebody: press the search at the top, type the name, press the chat with exactly that name, type into the field Message, press Send.",
        "com.google.android.youtube" to "A video starts when you press its title. Skip the ones marked Sponsored or Ad, and Shorts unless asked.",
        "com.instagram.android" to "Messages are behind the button at the top right. People are found with Search and explore.",
        "com.google.android.gm" to "A new mail: Compose. The fields are To, Subject and Compose email.",
        "com.google.android.apps.maps" to "After the place is found: Directions, then Start.",
        "com.spotify.music" to "Search is at the bottom. Press the song itself to play it.",
        "com.android.settings" to "Use its search at the top to find a setting.",
        "com.android.vending" to "Install needs the user's yes. It is done when Open appears.",
        "com.android.chrome" to "The address field is at the top. Close questions about signing in or cookies with the option that shares least.")

    fun of(app: String) = hints[app]
}
