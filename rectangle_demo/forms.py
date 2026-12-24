from django import forms


class RectangleForm(forms.Form):
    length = forms.IntegerField(
        label="Length",
        initial=10,
        min_value=1,
        help_text="Positive integer value for rectangle length.",
    )
    width = forms.IntegerField(
        label="Width",
        initial=5,
        min_value=1,
        help_text="Positive integer value for rectangle width.",
    )
