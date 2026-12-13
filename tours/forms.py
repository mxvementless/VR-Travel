from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Booking, Destination, Review, Tag, VRTour


class SignUpForm(UserCreationForm):
    email = forms.EmailField(label="Электронная почта")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


class TourForm(forms.ModelForm):
    class Meta:
        model = VRTour
        fields = ("title", "slug", "description", "destination", "tags",
                  "duration_minutes", "price", "is_published")


class CatalogFilterForm(forms.Form):
    q = forms.CharField(label="Поиск", max_length=150, required=False,
                        widget=forms.TextInput(attrs={"placeholder": "Название или локация"}))
    tag = forms.ModelChoiceField(label="Категория", queryset=Tag.objects.all(), required=False,
                                 to_field_name="slug", empty_label="Все категории")
    destination = forms.ModelChoiceField(label="Локация", queryset=Destination.objects.all(),
                                         required=False, empty_label="Все локации")


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ("scheduled_at",)
        widgets = {"scheduled_at": forms.DateTimeInput(attrs={"type": "datetime-local"})}


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ("rating", "comment")
        widgets = {"rating": forms.Select(choices=[(i, str(i)) for i in range(1, 6)])}
