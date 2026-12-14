"""
URL configuration for library project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path

from Book.views import BookDetailApiView, BookApiView
from authors.views import AuthorsAPIView, AuthorDetailAPIView
from Review.views import ReviewAPIList, ReviewAPIDETAIL
urlpatterns = [
    path('admin/', admin.site.urls),

    #authors
    path("api/v1/authorslist", AuthorsAPIView.as_view()),
    path("api/v1/authors/<int:pk>/", AuthorDetailAPIView.as_view()),

    #books
    path("api/books/", BookApiView.as_view(), name="book-list"),
    path("api/books/<int:pk>/", BookDetailApiView.as_view(), name="book-detail"),

    #review
    path("api/v1/reviewlist",ReviewAPIList.as_view()),

    path("api/v1/review/<int:pk>/", ReviewAPIDETAIL.as_view()),

]
