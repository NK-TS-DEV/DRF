from rest_framework import generics, status
from rest_framework.response import Response

from authors.models import Author
from authors.serializers import AuthorSerializer

class AuthorsAPIView(generics.ListCreateAPIView):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer



class AuthorDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer